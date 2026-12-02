"""
file_move.py -- Milestone 6.3: rename ONE file inside its folder, or move ONE file into another folder, both inside
authorized folders. Isolated core: not connected to main.py yet (Phase B2), decides nothing about permissions.
(Phase A core; Phase B1b-a amendment: lock chain from the drive root, exact identities, mandatory question-time binding.)

What it can do: change the name of one existing FILE (same folder, same extension), or move one existing FILE to an
existing folder (same name, same drive). It has no function that deletes, overwrites, copies, writes content or works
on folders. Standard library + file_manager only; no AI code; nothing goes to Gemini.

RULES (every one must pass, otherwise nothing changes):
  - both authorized folders pass file_manager.validate_folder() again; every folder on the way is a real, normal folder
  - the source is one existing regular FILE (not a folder, link, hidden/system/cloud/offline item), not inside a
    SAMMI-protected place, and has exactly ONE name (no hard links: a second name could be SAMMI's own data)
  - rename: the new name is one valid Windows name with the SAME extension; a case-only change (report.txt ->
    Report.txt) is allowed only when the target name is the very same file
  - move: the destination is an existing folder inside an authorized folder, not protected, not the same folder,
    same drive (same volume); the file keeps its name
  - NEVER overwrite: ReplaceIfExists is always FALSE; if anything with the target name exists (any letter case,
    including an 8.3 short name), Windows refuses and nothing changes

QUESTION-TIME BINDING (B1b-a, mandatory): check_move() records, without changing anything, the file identity
(volume, file id, size, modified time) and the identity (volume, file id) of EVERY folder from the drive root down to
the source and destination folders (MovePlan.identity, MovePlan.dirs). move() REQUIRES both values exactly as recorded
when the question was shown (expected=, expected_dirs=). It never generates replacements: missing or malformed values
are refused (R_ERROR) and values that differ from a fresh check are refused (R_CHANGED), before any handle is opened.
Supplied values never replace the handle checks below; they only add the binding to question time.
INTEGRATION NOTE: main.py does not call move() yet. Until Phase B2 passes plan.identity and plan.dirs from the question,
any caller that omits them is refused.

NO CHECK-THEN-ACT GAP (measured on this laptop; evidence: A0 %TEMP%\\sammi_m63a0_20261112_022237, B1a
%TEMP%\\sammi_m63b1a_20261112_120141, B1b-m %TEMP%\\sammi_m63b1bm_20261112_121817 and _n4diag_20261112_121951). Path-based
rename (os.rename / MoveFileEx) FOLLOWED a junction swapped in for a folder and moved a file outside the authorized
folder (A0). So move() never renames by path:
  1. LOCK CHAIN: it opens the drive root, then every folder below it ONE LEVEL AT A TIME RELATIVE TO THE PARENT HANDLE
     (NtCreateFile, one name, folders only, never following a link), each with list-directory access and share mode
     READ|WRITE but NOT DELETE, and keeps all of them open until it is done. While held, renaming or deleting any of
     those folders, or turning a NON-empty one into a junction, was refused from this and from another process (B1a,
     B1b-m: winerror 32 / 145). Each level must be a folder at exactly its expected real path with EXACTLY the recorded
     (volume serial 64-bit, file id 128-bit) from FILE_ID_INFO; a folder replaced by another real folder with the same
     name is caught this way (B1a X4: a path check accepted all 7 such replacements). Above the authorized folder:
     reparse points, offline and cloud items are refused (hidden/system are tolerated: the drive root usually has them);
     inside it: the full file_manager unsafe + hidden/system rules;
  2. it opens the file RELATIVE TO THE SOURCE LOCK (NtCreateFile FILE_OPEN, FILE_NON_DIRECTORY_FILE,
     FILE_OPEN_REPARSE_POINT, DELETE access, share READ only) and checks through that handle: regular normal file, ONE
     link, same identity as recorded, real location as expected;
  3. immediately before the rename it RE-READS every held folder handle and the file handle (attributes, identity,
     links); any change -> nothing is renamed;
  4. it renames THROUGH THE FILE HANDLE with NtSetInformationFile(FileRenameInformation, ReplaceIfExists = FALSE,
     RootDirectory = destination lock, one name). An EMPTY destination folder CAN still be turned into a junction while
     held (not prevented, B1a X5a); the rename then fails (0xC0000280 STATUS_REPARSE_POINT_NOT_RESOLVED or 0xC0000281
     STATUS_DIRECTORY_IS_A_REPARSE_POINT) and nothing is moved: 3,200 measured move attempts under attack, 0 files in a
     junction target (B1b-m);
  5. afterwards it checks through the handles: the file's real location == destination + name, same file id, the
     destination still the same real folder, and the link count. A file proven to be somewhere else is reported as
     R_REDIRECTED (never moved again automatically); a result that cannot be proven either way is R_VERIFY, also after
     any error once Windows reported the rename. A hard link added by someone else meanwhile cannot be prevented
     (measured) and is reported honestly. Nothing is ever undone by deleting.
DOCUMENTED LIMITATIONS: a source folder that becomes EMPTY after its last file was moved out can be turned into a
junction afterwards (B1b-m N4a); that does not affect the finished move, and any later operation refuses such a folder
(planning: R_PLACE_UNSAFE; execution: R_CHANGED). The empty destination conversion above is detected and refused, not
prevented. Measured on NTFS only (drive C:); ReFS, FAT, network drives, other volumes, directory symbolic links
(privilege not held) and administrator/SYSTEM attackers were NOT tested.
Every handle is closed on every path. Native calls go only through the frozen ALLOWED_API list (separate from
file_create.py's); ctypes and _winapi are imported only inside the native layer. No native layer -> nothing changes.
"""

import os
import stat
import struct
from collections import namedtuple
from types import MappingProxyType

import file_manager as fm

OPS = frozenset({"rename", "move"})

MovePlan = namedtuple("MovePlan", "ok reason op src_relative dst_relative src_path dst_path identity dirs")
MoveResult = namedtuple("MoveResult", "ok reason op src_relative dst_relative verified")
# volume = 64-bit volume serial and file_id = 128-bit file id (FILE_ID_INFO), as os.stat reports them (B1b-m N0: equal)
HandleInfo = namedtuple("HandleInfo", "attributes size links volume file_id mtime_ns")

# fixed reasons (never containing a name or path, so they are safe to speak)
R_OP = "I can only rename or move a file."
R_ROOT = "That authorized folder failed the safety check, so I did not change anything."
R_PATH = "The file must be given as plain folder and file names inside an authorized folder, without '..' or a drive."
R_MISSING = "That file does not exist."
R_NOT_FILE = "That is not a normal file, so I will not rename or move it."
R_PLACE_MISSING = "That place inside the folder does not exist."
R_PLACE_UNSAFE = "A folder on the way is a link, junction, cloud placeholder, hidden or system folder."
R_PROTECTED = "That is inside SAMMI's own folders, so I will not touch it."
R_HARDLINK = "This file has more than one name (a hard link), so I will not rename or move it."
R_NAME = "That new name is not allowed on Windows."
R_EXTENSION = "Renaming must keep the same file extension."
R_SAME = "That is already the file's name and place, so there is nothing to change."
R_SAME_FOLDER = "The file is already in that folder."
R_LONG = "That path would be too long."
R_EXISTS = "Something with that name already exists there, so I did not change anything."
R_DRIVE = "I only move files within the same drive."
R_IN_USE = "That file or folder is in use by another program right now, so I did not change anything. Close it and try again."
R_CHANGED = "That file or folder changed while I was checking it, so I did not change anything."
R_FAILED = "Windows did not let me do that."
R_VERIFY = ("Windows reported the change, but I could not confirm the result, so I can't say for sure what happened. "
            "Please check the folder yourself. I did not undo or delete anything.")
R_REDIRECTED = ("The file ended up somewhere other than the folder you chose. I did not move it again or delete anything. "
                "Please check it.")
R_LINK_ADDED = ("It was done, but another program gave the file a second name (a hard link) at the same time. "
                "Only the name I changed was affected.")
R_ERROR = "I could not check that, so I did not change anything."

# ---- Windows constants (Microsoft Learn: CreateFileW, NtCreateFile, NtSetInformationFile, FILE_ID_INFO; [MS-ERREF]) ----
DELETE = 0x00010000
SYNCHRONIZE = 0x00100000
FILE_LIST_DIRECTORY = 0x0001
FILE_TRAVERSE = 0x0020
FILE_READ_ATTRIBUTES = 0x0080
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
FILE_OPEN = 1  # NtCreateFile disposition: open an existing file only (never create, never supersede)
FILE_DIRECTORY_FILE = 0x00000001
FILE_SYNCHRONOUS_IO_NONALERT = 0x00000020
FILE_NON_DIRECTORY_FILE = 0x00000040
FILE_OPEN_REPARSE_POINT = 0x00200000
OBJ_CASE_INSENSITIVE = 0x00000040
FILE_ATTRIBUTE_DIRECTORY = 0x00000010
FILE_RENAME_INFORMATION_CLASS = 10  # FileRenameInformation
FILE_ID_INFO_CLASS = 18  # FileIdInfo (GetFileInformationByHandleEx)
FILE_ID_INFO_SIZE = 24  # ULONGLONG VolumeSerialNumber + FILE_ID_128 FileId
REPLACE_IF_EXISTS = 0  # ALWAYS false: never overwrite
STATUS_SUCCESS = 0x00000000
STATUS_OBJECT_NAME_COLLISION = 0xC0000035
STATUS_OBJECT_NAME_NOT_FOUND = 0xC0000034
STATUS_OBJECT_PATH_NOT_FOUND = 0xC000003A
STATUS_SHARING_VIOLATION = 0xC0000043
STATUS_ACCESS_DENIED = 0xC0000022
STATUS_FILE_IS_A_DIRECTORY = 0xC00000BA
STATUS_NOT_SAME_DEVICE = 0xC00000D4
STATUS_REPARSE_POINT_NOT_RESOLVED = 0xC0000280  # (earlier mislabelled ..._ENCOUNTERED; value and handling unchanged)
STATUS_DIRECTORY_IS_A_REPARSE_POINT = 0xC0000281
ERROR_SHARING_VIOLATION = 32
FOLDER_LOCK_ACCESS = FILE_LIST_DIRECTORY | FILE_TRAVERSE | FILE_READ_ATTRIBUTES | SYNCHRONIZE
FOLDER_LOCK_SHARE = FILE_SHARE_READ | FILE_SHARE_WRITE  # NOT FILE_SHARE_DELETE: the folder cannot be renamed or deleted
FILE_ACCESS = DELETE | FILE_READ_ATTRIBUTES | SYNCHRONIZE
FILE_SHARE = FILE_SHARE_READ  # while SAMMI holds the file, nobody else can write, rename or delete it
PROBE_ACCESS = FILE_READ_ATTRIBUTES | SYNCHRONIZE
PROBE_SHARE = 0x7
ALLOWED_API = MappingProxyType({
    "ntdll": frozenset({"NtCreateFile", "NtSetInformationFile"}),
    "kernel32": frozenset({"GetFinalPathNameByHandleW", "GetFileInformationByHandle", "GetFileInformationByHandleEx"}),
})
_FILETIME_TO_UNIX_NS_OFFSET = 116444736000000000  # 100-ns ticks between 1601-01-01 and 1970-01-01
MAX_VOLUME = 1 << 64
MAX_FILE_ID = 1 << 128


class ApiNotAllowed(Exception):
    """A native function outside ALLOWED_API was requested (raised before ctypes is touched)."""


def _norm(path):
    return os.path.normcase(os.path.abspath(str(path)))


def _split(rel, allow_empty):
    """Plain names separated by '\\' (no drive, no '/', no '..'), or None."""
    if rel is None or rel == "":
        return [] if allow_empty else None
    if not isinstance(rel, str) or "/" in rel or ":" in rel or rel.startswith("\\") or rel.endswith("\\"):
        return None
    parts = rel.split("\\")
    return parts if all(fm.check_name(p) is None for p in parts) else None


def _check_dirs(base, parts, home, environ, project_dir, lstat):
    """Walk existing normal folders below base. Returns (reason or None, folder path)."""
    current = base
    for part in parts:
        current = os.path.join(current, part)
        try:
            st = lstat(current)
        except FileNotFoundError:
            return R_PLACE_MISSING, None
        except OSError:
            return R_PLACE_UNSAFE, None
        attrs = getattr(st, "st_file_attributes", 0)
        if not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode) or attrs & (fm.UNSAFE_ATTRIBUTES | fm.SKIPPED_ATTRIBUTES):
            return R_PLACE_UNSAFE, None
        if fm.is_protected(current, home, environ=environ, project_dir=project_dir):
            return R_PROTECTED, None
    return None, current


def _ext(name):
    return os.path.splitext(name)[1].casefold()


def _chain(path):
    """Every folder from the drive root down to path, inclusive ('C:\\', 'C:\\Users', ...); [] if not a drive path."""
    drive, rest = os.path.splitdrive(str(path))
    if len(drive) != 2 or drive[1] != ":" or not rest.startswith("\\"):
        return []
    out = [drive + "\\"]
    for part in rest.split("\\"):
        if part:
            out.append(os.path.join(out[-1], part))
    return out


def _record_dirs(targets, lstat):
    """(path, st_dev, st_ino) for every folder from the drive root to each target; each folder once, in walk order."""
    dirs, seen = [], set()
    for target in targets:
        chain = _chain(target)
        if not chain:
            raise ValueError("not a drive path")
        for p in chain:
            if os.path.normcase(p) in seen:
                continue
            st = lstat(p)
            dirs.append((p, st.st_dev, st.st_ino))
            seen.add(os.path.normcase(p))
    return tuple(dirs)


def _int_in(x, low, high):
    return type(x) is int and low <= x < high


def _valid_identity(value):
    """(volume, file id, size, modified time ns): exactly 4 integers in range (bool is not an integer here)."""
    return (isinstance(value, tuple) and len(value) == 4 and _int_in(value[0], 0, MAX_VOLUME) and _int_in(value[1], 0, MAX_FILE_ID)
            and _int_in(value[2], 0, 1 << 63) and type(value[3]) is int)


def _valid_dirs(dirs):
    """A well-formed folder chain: non-empty tuple of (absolute path, volume, file id); the first entry is a drive root;
    no duplicates; every other entry's parent folder is listed before it (no gaps, one drive)."""
    if not isinstance(dirs, tuple) or not dirs:
        return False
    seen = set()
    for i, entry in enumerate(dirs):
        if not (isinstance(entry, tuple) and len(entry) == 3):
            return False
        path, volume, file_id = entry
        if not isinstance(path, str) or not _int_in(volume, 0, MAX_VOLUME) or not _int_in(file_id, 0, MAX_FILE_ID):
            return False
        chain = _chain(path)
        if not chain or os.path.normpath(path) != path or chain[-1] != path:
            return False
        key = os.path.normcase(path)
        if key in seen:
            return False
        if i == 0:
            if len(chain) != 1:
                return False
        elif len(chain) < 2 or os.path.normcase(chain[-2]) not in seen:
            return False
        seen.add(key)
    return True


def _plan(op, src_root, src_rel, dst_root, dst_parent, new_name, home, environ, project_dir, lstat, stat_fn, validate):
    """check_move() plus the validated authorized folder paths (for move()). Returns (MovePlan, roots)."""
    def no(reason):
        return MovePlan(False, reason, op, None, None, None, None, None, None), ()
    try:
        if op not in OPS:
            return no(R_OP)
        parts = _split(src_rel, allow_empty=False)
        if not parts:
            return no(R_PATH)
        val = validate or fm.validate_folder
        src_check = val(src_root, home, environ, project_dir)
        if not src_check.ok:
            return no(R_ROOT)
        roots = (src_check.path,)
        reason, src_dir = _check_dirs(src_check.path, parts[:-1], home, environ, project_dir, lstat)
        if reason:
            return no(reason)
        old_name = parts[-1]
        src_path = os.path.join(src_dir, old_name)
        if fm.is_protected(src_path, home, environ=environ, project_dir=project_dir):
            return no(R_PROTECTED)
        try:
            st = lstat(src_path)
        except FileNotFoundError:
            return no(R_MISSING)
        attrs = getattr(st, "st_file_attributes", 0)
        if not stat.S_ISREG(st.st_mode) or attrs & (fm.UNSAFE_ATTRIBUTES | fm.SKIPPED_ATTRIBUTES):
            return no(R_NOT_FILE)
        full = stat_fn(src_path)
        if full.st_nlink != 1:
            return no(R_HARDLINK)
        identity = (full.st_dev, full.st_ino, full.st_size, full.st_mtime_ns)
        if op == "rename":
            if not isinstance(new_name, str) or fm.check_name(new_name) is not None:
                return no(R_NAME)
            if new_name == old_name:
                return no(R_SAME)
            if _ext(new_name) != _ext(old_name):
                return no(R_EXTENSION)
            dst_dir, dst_name = src_dir, new_name
            dst_rel_parts = parts[:-1] + [new_name]
        else:
            dparts = _split(dst_parent, allow_empty=True)
            if dparts is None:
                return no(R_PATH)
            dst_check = val(dst_root, home, environ, project_dir)
            if not dst_check.ok:
                return no(R_ROOT)
            roots = (src_check.path, dst_check.path)
            reason, dst_dir = _check_dirs(dst_check.path, dparts, home, environ, project_dir, lstat)
            if reason:
                return no(reason)
            if _norm(dst_dir) == _norm(src_dir):
                return no(R_SAME_FOLDER)
            if os.path.splitdrive(dst_dir)[0].casefold() != os.path.splitdrive(src_dir)[0].casefold():
                return no(R_DRIVE)
            dst_name = old_name
            dst_rel_parts = dparts + [old_name]
        dst_path = os.path.join(dst_dir, dst_name)
        if len(dst_path) > fm.MAX_PATH_CHARS:
            return no(R_LONG)
        if fm.is_protected(dst_path, home, environ=environ, project_dir=project_dir):
            return no(R_PROTECTED)
        case_only = op == "rename" and dst_name.casefold() == old_name.casefold()
        if not case_only:
            try:
                lstat(dst_path)
                return no(R_EXISTS)
            except FileNotFoundError:
                pass
        dirs = _record_dirs((src_dir, dst_dir), lstat)
        by_path = {os.path.normcase(p): v for p, v, _i in dirs}
        if by_path[os.path.normcase(src_dir)] != by_path[os.path.normcase(dst_dir)]:
            return no(R_DRIVE)  # a different volume (by st_dev), also when the drive letter is the same
        plan = MovePlan(True, "ok", op, "\\".join(parts), "\\".join(dst_rel_parts), src_path, dst_path, identity, dirs)
        return plan, roots
    except Exception:  # noqa: BLE001  fail closed
        return no(R_ERROR)


def check_move(op, src_root, src_rel, dst_root=None, dst_parent="", new_name=None, home=None, environ=None,
               project_dir=None, lstat=os.lstat, stat_fn=os.stat, validate=None):
    """Every check, nothing changed. rename: (src_root, src_rel, new_name). move: (src_root, src_rel, dst_root,
    dst_parent). Returns MovePlan. plan.identity and plan.dirs, recorded now (when the question is shown), MUST be
    passed to move(expected=..., expected_dirs=...)."""
    return _plan(op, src_root, src_rel, dst_root, dst_parent, new_name, home, environ, project_dir, lstat, stat_fn, validate)[0]


def _plain(final_path):
    if isinstance(final_path, str) and final_path.startswith("\\\\?\\") and len(final_path) > 6 and final_path[5] == ":":
        return final_path[4:]
    return None


def _status_reason(status):
    return {STATUS_OBJECT_NAME_COLLISION: R_EXISTS, STATUS_SHARING_VIOLATION: R_IN_USE, STATUS_NOT_SAME_DEVICE: R_DRIVE,
            STATUS_REPARSE_POINT_NOT_RESOLVED: R_CHANGED, STATUS_DIRECTORY_IS_A_REPARSE_POINT: R_CHANGED,
            STATUS_OBJECT_NAME_NOT_FOUND: R_CHANGED, STATUS_OBJECT_PATH_NOT_FOUND: R_CHANGED,
            STATUS_FILE_IS_A_DIRECTORY: R_NOT_FILE}.get(status, R_FAILED)


def _close_all(ops, handles):
    """Close every handle (reverse order) even if one close fails; then report the first failure."""
    first = None
    for h in reversed(handles):
        try:
            ops.close(h)
        except Exception as e:  # noqa: BLE001
            first = first or e
    handles.clear()
    if first is not None:
        raise first


def move(op, src_root, src_rel, dst_root=None, dst_parent="", new_name=None, home=None, environ=None, project_dir=None,
         expected=None, expected_dirs=None, lstat=os.lstat, stat_fn=os.stat, validate=None, ops=None):
    """Rename / move after running every check again, through locked handles (see NO CHECK-THEN-ACT GAP above).
    expected = plan.identity and expected_dirs = plan.dirs from check_move() AT QUESTION TIME: both are REQUIRED.
    Missing / malformed -> R_ERROR; different from a fresh check -> R_CHANGED (both before any handle is opened).
    Never overwrites, never deletes. Returns MoveResult(ok, reason, op, src_relative, dst_relative, verified). Never raises."""
    def no(reason):
        return MoveResult(False, reason, op, None, None, False)
    plan, roots = _plan(op, src_root, src_rel, dst_root, dst_parent, new_name, home, environ, project_dir, lstat, stat_fn, validate)
    if not plan.ok:
        return no(plan.reason)
    # mandatory question-time binding: never generated here, never optional
    if not (_valid_identity(expected) and _valid_dirs(expected_dirs)):
        return no(R_ERROR)
    if not (_valid_identity(plan.identity) and _valid_dirs(plan.dirs)):
        return no(R_ERROR)
    if expected != plan.identity or expected_dirs != plan.dirs:
        return no(R_CHANGED)
    state = {"renamed": False}
    handles = []
    try:
        ops = ops or _WinOps()
        try:
            return _locked_move(ops, plan, expected_dirs, roots, handles, state)
        finally:
            _close_all(ops, handles)
    except Exception:  # noqa: BLE001  native layer unavailable or unexpected: nothing more is done
        if state["renamed"]:
            return MoveResult(False, R_VERIFY, op, plan.src_relative, plan.dst_relative, False)
        return no(R_FAILED)


def _locked_move(ops, plan, dirs, roots, handles, state):
    """Steps 1-5 of NO CHECK-THEN-ACT GAP. Every handle it opens is appended to `handles` (closed by the caller)."""
    op = plan.op

    def no(reason):
        return MoveResult(False, reason, op, None, None, False)
    index = {os.path.normcase(p): (v, i) for p, v, i in dirs}
    norm_roots = tuple(_norm(r).rstrip("\\") for r in roots)

    def inside(path):
        n = _norm(path).rstrip("\\")
        return any(n == r or n.startswith(r + "\\") for r in norm_roots)

    def dir_ok(path, h):
        info = ops.info(h)
        bad = fm.UNSAFE_ATTRIBUTES | (fm.SKIPPED_ATTRIBUTES if inside(path) else 0)
        real = _plain(ops.final_path(h))
        return bool(info.attributes & FILE_ATTRIBUTE_DIRECTORY and not info.attributes & bad and real is not None
                    and _norm(real) == _norm(path) and (info.volume, info.file_id) == index.get(os.path.normcase(path)))

    src_dir, dst_dir = os.path.dirname(plan.src_path), os.path.dirname(plan.dst_path)
    old_name, dst_name = os.path.basename(plan.src_path), os.path.basename(plan.dst_path)
    held = {}  # normcase(path) -> (path, handle)
    # 1. the lock chain: drive root by path, every lower folder relative to its parent handle
    try:
        root = dirs[0][0]
        h = ops.open_dir(root)
        handles.append(h)
        held[os.path.normcase(root)] = (root, h)
        if not dir_ok(root, h):
            return no(R_CHANGED)
        for target in (src_dir, dst_dir):
            chain = _chain(target)
            if not chain or os.path.normcase(chain[0]) != os.path.normcase(root):
                return no(R_CHANGED)
            for parent, child in zip(chain, chain[1:]):
                if os.path.normcase(child) in held:
                    continue
                status, ch = ops.open_child_dir(held[os.path.normcase(parent)][1], os.path.basename(child))
                if status != STATUS_SUCCESS or ch is None:
                    return no(_status_reason(status))
                handles.append(ch)
                held[os.path.normcase(child)] = (child, ch)
                if not dir_ok(child, ch):
                    return no(R_CHANGED)
    except OSError as e:
        return no(R_IN_USE if getattr(e, "winerror", None) == ERROR_SHARING_VIOLATION else R_CHANGED)
    src_lock, dst_lock = held[os.path.normcase(src_dir)][1], held[os.path.normcase(dst_dir)][1]
    if ops.info(dst_lock).volume != ops.info(src_lock).volume:
        return no(R_DRIVE)
    bad_file = fm.UNSAFE_ATTRIBUTES | fm.SKIPPED_ATTRIBUTES
    # 2. the file, relative to the source lock
    status, fh = ops.open_file(src_lock, old_name)
    if status != STATUS_SUCCESS or fh is None:
        return no(_status_reason(status))
    try:
        fi = ops.info(fh)
        if fi.attributes & FILE_ATTRIBUTE_DIRECTORY or fi.attributes & bad_file:
            return no(R_NOT_FILE)
        if fi.links != 1:
            return no(R_HARDLINK)
        if (fi.volume, fi.file_id, fi.size, fi.mtime_ns) != tuple(plan.identity):
            return no(R_CHANGED)
        real = _plain(ops.final_path(fh))
        if real is None or _norm(real) != _norm(plan.src_path):
            return no(R_CHANGED)
        if op == "rename" and dst_name.casefold() == old_name.casefold():
            pst, probe = ops.open_probe(dst_lock, dst_name)  # case-only: the target must be this very file
            if pst == STATUS_SUCCESS and probe is not None:
                try:
                    if ops.info(probe).file_id != fi.file_id:
                        return no(R_EXISTS)
                finally:
                    ops.close(probe)
            elif pst not in (STATUS_OBJECT_NAME_NOT_FOUND,):
                return no(_status_reason(pst))
        # 3. re-read EVERY held handle immediately before the rename
        for path, hh in held.values():
            if not dir_ok(path, hh):
                return no(R_CHANGED)
        fi2 = ops.info(fh)
        if fi2.attributes & FILE_ATTRIBUTE_DIRECTORY or fi2.attributes & bad_file:
            return no(R_CHANGED)
        if fi2.links != 1:
            return no(R_HARDLINK)
        if (fi2.volume, fi2.file_id, fi2.size, fi2.mtime_ns) != tuple(plan.identity):
            return no(R_CHANGED)
        # 4. the rename through the file handle
        status = ops.rename(fh, dst_lock, dst_name)
        if status != STATUS_SUCCESS:
            return no(_status_reason(status))
        state["renamed"] = True
        # 5. prove the place through the handles
        try:
            after = ops.info(fh)
            real_after = _plain(ops.final_path(fh))
            dinfo = ops.info(dst_lock)
            redirected = real_after is not None and _norm(real_after) != _norm(plan.dst_path)
            verified = bool(real_after is not None and not redirected and real_after.endswith(dst_name)
                            and (after.volume, after.file_id) == tuple(plan.identity[:2])
                            and not dinfo.attributes & fm.FILE_ATTRIBUTE_REPARSE_POINT
                            and (dinfo.volume, dinfo.file_id) == index.get(os.path.normcase(dst_dir)))
            link_added = after.links != 1
        except Exception:  # noqa: BLE001
            redirected, verified, link_added = False, False, False
    finally:
        ops.close(fh)
    if redirected:
        return MoveResult(False, R_REDIRECTED, op, plan.src_relative, plan.dst_relative, False)
    if not verified:
        return MoveResult(False, R_VERIFY, op, plan.src_relative, plan.dst_relative, False)
    if link_added:
        return MoveResult(False, R_LINK_ADDED, op, plan.src_relative, plan.dst_relative, True)
    return MoveResult(True, "ok", op, plan.src_relative, plan.dst_relative, True)


def spoken_result(result):
    """Text that is safe to SPEAK: never a name or path."""
    if result is None:
        return R_ERROR
    if result.ok:
        return "I renamed the file." if result.op == "rename" else "I moved the file."
    return result.reason


# ---- the native layer (Windows only; only the functions in ALLOWED_API) -----------------------------------------------
def check_api(dll, name):
    if name not in ALLOWED_API.get(dll, ()):
        raise ApiNotAllowed(f"{dll}.{name} is not an allowed file_move function")


def _one_name(name):
    if not isinstance(name, str) or not name or "\\" in name or "/" in name or ":" in name or len(name) > fm.MAX_NAME_CHARS:
        raise ValueError("one plain name only")


class _WinOps:
    """Real Windows operations: the folder lock chain, a file handle opened relative to the source lock, handle rename."""

    def __init__(self):
        self._fns = {}
        self._ct = None
        self._s = None

    def _ctypes(self):
        if self._ct is None:
            import ctypes
            self._ct = ctypes
        return self._ct

    def _structs(self):
        if self._s is None:
            ct = self._ctypes()

            class UNICODE_STRING(ct.Structure):
                _fields_ = [("Length", ct.c_ushort), ("MaximumLength", ct.c_ushort), ("Buffer", ct.c_wchar_p)]

            class OBJECT_ATTRIBUTES(ct.Structure):
                _fields_ = [("Length", ct.c_ulong), ("RootDirectory", ct.c_void_p), ("ObjectName", ct.POINTER(UNICODE_STRING)),
                            ("Attributes", ct.c_ulong), ("SecurityDescriptor", ct.c_void_p), ("SecurityQualityOfService", ct.c_void_p)]

            class IO_STATUS_BLOCK(ct.Structure):
                _fields_ = [("Status", ct.c_void_p), ("Information", ct.c_size_t)]

            class BY_HANDLE_FILE_INFORMATION(ct.Structure):
                _fields_ = [("dwFileAttributes", ct.c_uint32), ("times", ct.c_uint32 * 6), ("dwVolumeSerialNumber", ct.c_uint32),
                            ("nFileSizeHigh", ct.c_uint32), ("nFileSizeLow", ct.c_uint32), ("nNumberOfLinks", ct.c_uint32),
                            ("nFileIndexHigh", ct.c_uint32), ("nFileIndexLow", ct.c_uint32)]

            class FILE_ID_INFO(ct.Structure):
                _fields_ = [("VolumeSerialNumber", ct.c_ulonglong), ("FileId", ct.c_ubyte * 16)]
            if ct.sizeof(FILE_ID_INFO) != FILE_ID_INFO_SIZE:
                raise OSError("unexpected FILE_ID_INFO size")
            self._s = (UNICODE_STRING, OBJECT_ATTRIBUTES, IO_STATUS_BLOCK, BY_HANDLE_FILE_INFORMATION, FILE_ID_INFO)
        return self._s

    def _fn(self, dll, name):
        check_api(dll, name)
        if (dll, name) not in self._fns:
            ct = self._ctypes()
            us, oa, iosb, bhfi, _fid = self._structs()
            sig = {
                "NtCreateFile": (ct.c_long, [ct.POINTER(ct.c_void_p), ct.c_ulong, ct.POINTER(oa), ct.POINTER(iosb), ct.c_void_p,
                                             ct.c_ulong, ct.c_ulong, ct.c_ulong, ct.c_ulong, ct.c_void_p, ct.c_ulong]),
                "NtSetInformationFile": (ct.c_long, [ct.c_void_p, ct.POINTER(iosb), ct.c_void_p, ct.c_ulong, ct.c_int]),
                "GetFinalPathNameByHandleW": (ct.c_uint32, [ct.c_void_p, ct.c_wchar_p, ct.c_uint32, ct.c_uint32]),
                "GetFileInformationByHandle": (ct.c_int, [ct.c_void_p, ct.POINTER(bhfi)]),
                "GetFileInformationByHandleEx": (ct.c_int, [ct.c_void_p, ct.c_int, ct.c_void_p, ct.c_uint32]),
            }[name]
            fn = getattr(ct.WinDLL(dll, use_last_error=True), name)
            fn.restype, fn.argtypes = sig
            self._fns[(dll, name)] = fn
        return self._fns[(dll, name)]

    def open_dir(self, path):
        """A folder by path (used for the drive root only); never what a link points to; share READ|WRITE, never DELETE."""
        import _winapi
        return _winapi.CreateFile(path, FOLDER_LOCK_ACCESS, FOLDER_LOCK_SHARE, 0, OPEN_EXISTING,
                                  FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT, 0)

    def info(self, handle):
        """Attributes, size, links, modified time (GetFileInformationByHandle) + the 64-bit volume serial and the
        128-bit file id (GetFileInformationByHandleEx FileIdInfo). Any failure raises: no 32-bit fallback."""
        ct = self._ctypes()
        s = self._structs()
        b = s[3]()
        if not self._fn("kernel32", "GetFileInformationByHandle")(int(handle), ct.byref(b)):
            raise OSError("GetFileInformationByHandle failed")
        fid = s[4]()
        if not self._fn("kernel32", "GetFileInformationByHandleEx")(int(handle), FILE_ID_INFO_CLASS, ct.byref(fid), FILE_ID_INFO_SIZE):
            raise OSError("GetFileInformationByHandleEx(FileIdInfo) failed")
        ft = (b.times[5] << 32) | b.times[4]  # ftLastWriteTime
        return HandleInfo(b.dwFileAttributes, (b.nFileSizeHigh << 32) | b.nFileSizeLow, b.nNumberOfLinks, int(fid.VolumeSerialNumber),
                          int.from_bytes(bytes(fid.FileId), "little"), (ft - _FILETIME_TO_UNIX_NS_OFFSET) * 100)

    def final_path(self, handle):
        ct = self._ctypes()
        buf = ct.create_unicode_buffer(1024)
        n = self._fn("kernel32", "GetFinalPathNameByHandleW")(int(handle), buf, 1024, 0)
        if n == 0 or n >= 1024:
            raise OSError("GetFinalPathNameByHandleW failed")
        return buf.value

    def _nt_open(self, root, name, access, share, options):
        _one_name(name)
        ct = self._ctypes()
        us_t, oa_t, iosb_t, _b, _f = self._structs()
        us = us_t(len(name) * 2, len(name) * 2, name)
        oa = oa_t(ct.sizeof(oa_t), int(root), ct.pointer(us), OBJ_CASE_INSENSITIVE, None, None)
        iosb, h = iosb_t(), ct.c_void_p()
        status = self._fn("ntdll", "NtCreateFile")(ct.byref(h), access, ct.byref(oa), ct.byref(iosb), None, 0, share, FILE_OPEN,
                                                   options | FILE_SYNCHRONOUS_IO_NONALERT | FILE_OPEN_REPARSE_POINT, None, 0)
        status &= 0xFFFFFFFF
        return status, (h.value if status == STATUS_SUCCESS else None)

    def open_child_dir(self, parent, name):
        """One folder relative to the parent's lock handle: folders only, never following a link, share READ|WRITE."""
        return self._nt_open(parent, name, FOLDER_LOCK_ACCESS, FOLDER_LOCK_SHARE, FILE_DIRECTORY_FILE)

    def open_file(self, src_lock, name):
        """The file, relative to the locked source folder, with DELETE access and share READ only."""
        return self._nt_open(src_lock, name, FILE_ACCESS, FILE_SHARE, FILE_NON_DIRECTORY_FILE)

    def open_probe(self, dst_lock, name):
        """Read-attributes only: is the case-only target name this very file?"""
        return self._nt_open(dst_lock, name, PROBE_ACCESS, PROBE_SHARE, FILE_NON_DIRECTORY_FILE)

    def rename(self, fh, dst_lock, name):
        """FileRenameInformation through the file handle: ReplaceIfExists FALSE, RootDirectory = destination lock."""
        _one_name(name)
        ct = self._ctypes()
        data = name.encode("utf-16-le")
        buf = struct.pack("<I4xQI", REPLACE_IF_EXISTS, int(dst_lock), len(data)) + data
        cbuf = ct.create_string_buffer(buf, len(buf))
        iosb = self._structs()[2]()
        status = self._fn("ntdll", "NtSetInformationFile")(int(fh), ct.byref(iosb), cbuf, len(buf), FILE_RENAME_INFORMATION_CLASS)
        return status & 0xFFFFFFFF

    def close(self, handle):
        import _winapi
        _winapi.CloseHandle(int(handle))
