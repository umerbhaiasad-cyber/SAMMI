"""
file_create.py -- Milestone 6.2 Phase A: create ONE new folder or ONE new EMPTY .txt file inside an authorized folder.

Kept separate from file_manager.py on purpose: file_manager.py stays read-only (M6.1). This module can only CREATE
something new. It has no function that writes content, overwrites, renames, moves or deletes anything, and it never
opens an existing file. It decides nothing about permissions and is not connected to main.py yet (Phase B: the action
will be SENSITIVE, asking every time). Standard library + file_manager only; no AI code; nothing goes to Gemini.

RULES (every one must pass, otherwise nothing is created):
  - the authorized folder passes file_manager.validate_folder() again right now (inside the user folder, not AppData /
    OneDrive / SAMMI's own places, no links/junctions/hidden/system anywhere on the way, real location == path)
  - the place inside it ("parent") is given as plain folder names (e.g. "Work\\2026"): no '..', no drive, no '/',
    every name valid for Windows; every folder on the way already exists and is a real, normal folder (no parents are
    ever created)
  - the new name is ONE valid Windows name (no reserved names, no trailing dot/space, no invisible/bidi characters);
    a new file must end in ".txt" and have a real name before it; the full path stays within 260 characters
  - the new item must not be (or be inside) a SAMMI-protected place
  - NEVER overwrite: created with disposition FILE_CREATE, so if anything with that name already exists (any letter
    case) Windows refuses and nothing is touched. A new file is opened only for reading attributes: 0 bytes.
check_create() runs every check without creating anything (for the confirmation question in Phase B); create() runs
every check again right before creating (the folder or file may have changed after the question).

NO CHECK-THEN-CREATE GAP (TOCTOU revision, 2026-11-11). Measured on this laptop's Windows 11 (evidence in the report):
a path-based os.mkdir / os.open(O_EXCL) FOLLOWED a junction swapped in for the parent between the check and the
create and made the item OUTSIDE the authorized folder; O_EXCL does not protect parent folders. So create() never
creates by path. Instead:
  1. it opens the parent folder itself (CreateFile, FILE_FLAG_OPEN_REPARSE_POINT) with list-directory access and
     share mode READ only. While SAMMI holds that handle, nobody else can rename, move or delete that folder, open it
     for writing or deleting, or rename any folder above it (all refused by Windows, measured);
  2. it checks THROUGH THAT HANDLE that the object is a real, normal folder (no reparse point, not hidden/system/
     cloud) and that its real location is exactly the expected parent path (GetFinalPathNameByHandleW);
  3. it creates the new item RELATIVE TO THAT HANDLE with NtCreateFile (RootDirectory = handle, ObjectName = the single
     new name, FILE_CREATE, FILE_OPEN_REPARSE_POINT). No path is resolved again, so a swapped or renamed folder above
     cannot redirect it. The one change the lock cannot stop -- an EMPTY locked folder being turned into a junction in
     place via a write-attributes handle -- makes NtCreateFile fail with STATUS_REPARSE_POINT_ENCOUNTERED: nothing is
     created anywhere (measured);
  4. it checks the new item THROUGH ITS OWN HANDLE (right type, 0 bytes, no reparse point, real location == parent +
     name). If that fails SAMMI says so honestly. (It does NOT delete anything: this milestone has no delete.)
Native calls go only through the frozen ALLOWED_API list (checked before ctypes is touched); ctypes and _winapi are
imported only inside the functions that need them. If they are unavailable, nothing is created (fail closed).
"""

import os
import stat
from collections import namedtuple
from types import MappingProxyType

import file_manager as fm

KINDS = frozenset({"folder", "file"})
TEXT_EXTENSION = ".txt"

CreatePlan = namedtuple("CreatePlan", "ok reason kind relative path")
CreateResult = namedtuple("CreateResult", "ok reason kind relative path verified")

# fixed reasons (never containing a name or path, so they are safe to speak)
R_KIND = "I can only create a folder or an empty text file."
R_ROOT = "That authorized folder failed the safety check, so I did not create anything."
R_PARENT_FORM = "The place inside the folder must be plain folder names, without '..' or a drive."
R_PARENT_MISSING = "That place inside the folder does not exist. I do not create missing folders on the way."
R_PARENT_UNSAFE = "A folder on the way is a link, junction, cloud placeholder, hidden or system folder."
R_NAME = "That name is not allowed on Windows."
R_EXTENSION = "A new file must be a text file ending in .txt."
R_PROTECTED = "That would be inside SAMMI's own folders, so I will not create it."
R_LONG = "That path would be too long."
R_EXISTS = "Something with that name already exists there, so I did not change anything."
R_FAILED = "Windows did not let me create it."
R_VERIFY = ("I created it, but I could not confirm it is where and what it should be. Please check that folder "
            "yourself; I did not delete anything.")
R_ERROR = "I could not check that, so I did not create anything."
R_IN_USE = "That folder is in use by another program right now, so I did not create anything. Try again in a moment."
R_CHANGED = "That folder changed while I was checking it, so I did not create anything."

# ---- Windows constants (Microsoft Learn: CreateFileW, NtCreateFile, GetFinalPathNameByHandleW, ntstatus.h) ----------
FILE_LIST_DIRECTORY = 0x0001
FILE_TRAVERSE = 0x0020
FILE_READ_ATTRIBUTES = 0x0080
SYNCHRONIZE = 0x00100000
FILE_SHARE_READ = 0x00000001
OPEN_EXISTING = 3
FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
FILE_CREATE = 2  # NtCreateFile disposition: fail if it exists (never FILE_SUPERSEDE / FILE_OVERWRITE*)
FILE_DIRECTORY_FILE = 0x00000001
FILE_SYNCHRONOUS_IO_NONALERT = 0x00000020
FILE_NON_DIRECTORY_FILE = 0x00000040
FILE_OPEN_REPARSE_POINT = 0x00200000
OBJ_CASE_INSENSITIVE = 0x00000040
FILE_ATTRIBUTE_NORMAL = 0x00000080
FILE_ATTRIBUTE_DIRECTORY = 0x00000010
STATUS_SUCCESS = 0x00000000
STATUS_OBJECT_NAME_COLLISION = 0xC0000035
STATUS_REPARSE_POINT_ENCOUNTERED = 0xC0000280
ERROR_SHARING_VIOLATION = 32
PARENT_LOCK_ACCESS = FILE_LIST_DIRECTORY | FILE_TRAVERSE | FILE_READ_ATTRIBUTES | SYNCHRONIZE
CHILD_ACCESS = FILE_READ_ATTRIBUTES | SYNCHRONIZE
ALLOWED_API = MappingProxyType({
    "ntdll": frozenset({"NtCreateFile"}),
    "kernel32": frozenset({"GetFinalPathNameByHandleW", "GetFileInformationByHandle"}),
})

HandleInfo = namedtuple("HandleInfo", "attributes size")


class ApiNotAllowed(Exception):
    """A native function outside ALLOWED_API was requested (raised before ctypes is touched)."""


def _norm(path):
    return os.path.normcase(os.path.abspath(str(path)))


def _split_parent(parent):
    """List of folder names, or None if the form is not allowed. '' / None = the authorized folder itself."""
    if parent is None or parent == "":
        return []
    if not isinstance(parent, str) or "/" in parent or ":" in parent or parent.startswith("\\") or parent.endswith("\\"):
        return None
    parts = parent.split("\\")
    if any(fm.check_name(p) is not None for p in parts):
        return None
    return parts


def _normal_dir(path, lstat):
    """True for one existing, real, normal folder (never follows a link)."""
    st = lstat(path)
    attrs = getattr(st, "st_file_attributes", 0)
    return stat.S_ISDIR(st.st_mode) and not stat.S_ISLNK(st.st_mode) and not attrs & (fm.UNSAFE_ATTRIBUTES | fm.SKIPPED_ATTRIBUTES)


def check_create(kind, root, parent, name, home=None, environ=None, project_dir=None,
                 lstat=os.lstat, validate=None):
    """Every check, nothing created. Returns CreatePlan(ok, reason, kind, relative, full_path)."""
    try:
        if kind not in KINDS:
            return CreatePlan(False, R_KIND, kind, None, None)
        if not isinstance(name, str) or fm.check_name(name) is not None:
            return CreatePlan(False, R_NAME, kind, None, None)
        if kind == "file":
            stem = name[:-len(TEXT_EXTENSION)]
            if not name.lower().endswith(TEXT_EXTENSION) or not stem.strip(". ") or stem != stem.rstrip(" ."):
                return CreatePlan(False, R_EXTENSION, kind, None, None)
        parts = _split_parent(parent)
        if parts is None:
            return CreatePlan(False, R_PARENT_FORM, kind, None, None)
        check = (validate or fm.validate_folder)(root, home, environ, project_dir)
        if not check.ok:
            return CreatePlan(False, R_ROOT, kind, None, None)
        current = check.path
        for part in parts:
            current = os.path.join(current, part)
            try:
                if not _normal_dir(current, lstat):
                    return CreatePlan(False, R_PARENT_UNSAFE, kind, None, None)
            except FileNotFoundError:
                return CreatePlan(False, R_PARENT_MISSING, kind, None, None)
            except OSError:
                return CreatePlan(False, R_PARENT_UNSAFE, kind, None, None)
            if fm.is_protected(current, home, environ=environ, project_dir=project_dir):
                return CreatePlan(False, R_PROTECTED, kind, None, None)
        target = os.path.join(current, name)
        if len(target) > fm.MAX_PATH_CHARS:
            return CreatePlan(False, R_LONG, kind, None, None)
        if fm.is_protected(target, home, environ=environ, project_dir=project_dir):
            return CreatePlan(False, R_PROTECTED, kind, None, None)
        try:
            lstat(target)
            return CreatePlan(False, R_EXISTS, kind, None, None)
        except FileNotFoundError:
            pass
        relative = "\\".join(parts + [name])
        return CreatePlan(True, "ok", kind, relative, target)
    except Exception:  # noqa: BLE001  fail closed
        return CreatePlan(False, R_ERROR, kind, None, None)


def _plain(final_path):
    """GetFinalPathNameByHandleW gives '\\\\?\\C:\\...'. Only a local drive path is accepted; anything else -> None."""
    if isinstance(final_path, str) and final_path.startswith("\\\\?\\") and len(final_path) > 6 and final_path[5] == ":":
        return final_path[4:]
    return None


def create(kind, root, parent, name, home=None, environ=None, project_dir=None, lstat=os.lstat, validate=None, ops=None):
    """Create the new folder or empty .txt file after running every check again, relative to a locked handle of the
    parent folder (see NO CHECK-THEN-CREATE GAP above). Never overwrites, never deletes.
    Returns CreateResult(ok, reason, kind, relative, full_path, verified). Never raises."""
    plan = check_create(kind, root, parent, name, home, environ, project_dir, lstat, validate)
    if not plan.ok:
        return CreateResult(False, plan.reason, kind, None, None, False)
    target = plan.path
    parent_dir = os.path.dirname(target)
    try:
        ops = ops or _WinOps()
        try:
            lock = ops.open_dir(parent_dir)
        except OSError as e:
            return CreateResult(False, R_IN_USE if getattr(e, "winerror", None) == ERROR_SHARING_VIOLATION else R_CHANGED,
                                kind, None, None, False)
        try:
            info = ops.info(lock)
            if not info.attributes & FILE_ATTRIBUTE_DIRECTORY or info.attributes & (fm.UNSAFE_ATTRIBUTES | fm.SKIPPED_ATTRIBUTES):
                return CreateResult(False, R_CHANGED, kind, None, None, False)
            real_parent = _plain(ops.final_path(lock))
            if real_parent is None or _norm(real_parent) != _norm(parent_dir):
                return CreateResult(False, R_CHANGED, kind, None, None, False)
            status, child = ops.create_child(lock, name, kind == "folder")
            if status == STATUS_OBJECT_NAME_COLLISION:
                return CreateResult(False, R_EXISTS, kind, None, None, False)
            if status == STATUS_REPARSE_POINT_ENCOUNTERED:
                return CreateResult(False, R_CHANGED, kind, None, None, False)
            if status != STATUS_SUCCESS or child is None:
                return CreateResult(False, R_FAILED, kind, None, None, False)
            try:
                cinfo = ops.info(child)
                real_child = _plain(ops.final_path(child))
                is_dir = bool(cinfo.attributes & FILE_ATTRIBUTE_DIRECTORY)
                verified = bool(real_child is not None and _norm(real_child) == _norm(target)
                                and not cinfo.attributes & fm.FILE_ATTRIBUTE_REPARSE_POINT
                                and (is_dir if kind == "folder" else (not is_dir and cinfo.size == 0)))
            except Exception:  # noqa: BLE001
                verified = False
            finally:
                ops.close(child)
        finally:
            ops.close(lock)
    except Exception:  # noqa: BLE001  native layer unavailable or unexpected: nothing more is done
        return CreateResult(False, R_FAILED, kind, None, None, False)
    if not verified:
        return CreateResult(False, R_VERIFY, kind, plan.relative, target, False)
    return CreateResult(True, "ok", kind, plan.relative, target, True)


# ---- the native layer (Windows only; only the functions in ALLOWED_API) -----------------------------------------------
def check_api(dll, name):
    if name not in ALLOWED_API.get(dll, ()):
        raise ApiNotAllowed(f"{dll}.{name} is not an allowed file_create function")


class _WinOps:
    """Real Windows operations: a locked parent handle and handle-relative creation."""

    def __init__(self):
        self._fns = {}
        self._ct = None

    def _ctypes(self):
        if self._ct is None:
            import ctypes
            self._ct = ctypes
        return self._ct

    def _fn(self, dll, name):
        check_api(dll, name)
        if (dll, name) not in self._fns:
            ct = self._ctypes()
            lib = ct.WinDLL(dll, use_last_error=True)
            fn = getattr(lib, name)
            fn.restype, fn.argtypes = self._signature(name)
            self._fns[(dll, name)] = fn
        return self._fns[(dll, name)]

    def _structs(self):
        ct = self._ctypes()
        if not hasattr(self, "_s"):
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
            self._s = (UNICODE_STRING, OBJECT_ATTRIBUTES, IO_STATUS_BLOCK, BY_HANDLE_FILE_INFORMATION)
        return self._s

    def _signature(self, name):
        ct = self._ctypes()
        us, oa, iosb, bhfi = self._structs()
        return {
            "NtCreateFile": (ct.c_long, [ct.POINTER(ct.c_void_p), ct.c_ulong, ct.POINTER(oa), ct.POINTER(iosb), ct.c_void_p,
                                         ct.c_ulong, ct.c_ulong, ct.c_ulong, ct.c_ulong, ct.c_void_p, ct.c_ulong]),
            "GetFinalPathNameByHandleW": (ct.c_uint32, [ct.c_void_p, ct.c_wchar_p, ct.c_uint32, ct.c_uint32]),
            "GetFileInformationByHandle": (ct.c_int, [ct.c_void_p, ct.POINTER(bhfi)]),
        }[name]

    def open_dir(self, path):
        """The parent folder itself (never what a link points to), share READ only: the lock."""
        import _winapi
        return _winapi.CreateFile(path, PARENT_LOCK_ACCESS, FILE_SHARE_READ, 0, OPEN_EXISTING,
                                  FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT, 0)

    def info(self, handle):
        ct = self._ctypes()
        bhfi = self._structs()[3]()
        if not self._fn("kernel32", "GetFileInformationByHandle")(int(handle), ct.byref(bhfi)):
            raise OSError("GetFileInformationByHandle failed")
        return HandleInfo(bhfi.dwFileAttributes, (bhfi.nFileSizeHigh << 32) | bhfi.nFileSizeLow)

    def final_path(self, handle):
        ct = self._ctypes()
        buf = ct.create_unicode_buffer(1024)
        n = self._fn("kernel32", "GetFinalPathNameByHandleW")(int(handle), buf, 1024, 0)
        if n == 0 or n >= 1024:
            raise OSError("GetFinalPathNameByHandleW failed")
        return buf.value

    def create_child(self, lock, name, folder):
        """NtCreateFile relative to the locked parent: ONE name, FILE_CREATE (never overwrite), no reparse following.
        Returns (NTSTATUS as unsigned int, child handle or None)."""
        if not isinstance(name, str) or not name or "\\" in name or "/" in name or len(name) > fm.MAX_NAME_CHARS:
            raise ValueError("one plain name only")
        ct = self._ctypes()
        us_t, oa_t, iosb_t, _b = self._structs()
        us = us_t(len(name) * 2, len(name) * 2, name)
        oa = oa_t(ct.sizeof(oa_t), int(lock), ct.pointer(us), OBJ_CASE_INSENSITIVE, None, None)
        iosb = iosb_t()
        h = ct.c_void_p()
        options = FILE_SYNCHRONOUS_IO_NONALERT | FILE_OPEN_REPARSE_POINT | (FILE_DIRECTORY_FILE if folder else FILE_NON_DIRECTORY_FILE)
        status = self._fn("ntdll", "NtCreateFile")(ct.byref(h), CHILD_ACCESS, ct.byref(oa), ct.byref(iosb), None,
                                                   FILE_ATTRIBUTE_NORMAL, FILE_SHARE_READ, FILE_CREATE, options, None, 0)
        status &= 0xFFFFFFFF
        return status, (h.value if status == STATUS_SUCCESS else None)

    def close(self, handle):
        import _winapi
        _winapi.CloseHandle(int(handle))


def spoken_result(result):
    """Text that is safe to SPEAK: never a name or path."""
    if result is None:
        return R_ERROR
    if result.ok:
        return "I created the folder." if result.kind == "folder" else "I created the empty text file."
    return result.reason
