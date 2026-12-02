# SAMMI ko Gmail se connect karna (Tareeqa 2: Google ka official login)

Ye kaam **sirf ek baar** karna hai, takreeban 10-15 minute lagte hain. Ye sab aapke apne Google account par hota hai,
is liye ye steps aap khud karoge. Google ke page par buttons ke naam English mein hain, wahi yahan likhe hain.
Kabhi Google naam thoda badal deta hai. Agar koi button na mile to mujhe screenshot bhej do, main bata dunga.

SAMMI ko sirf **"email bhejne"** ki ijazat milegi (`gmail.send`). Wo aapka inbox **nahi parh sakta**, aur koi
password SAMMI ke paas nahi hota. Login ki chaabi Windows Credential Manager mein rehti hai.

---

> **2026-11-26 update:** Hissa A aur B Claude ne kar diye hain. Project `sammi-515911` hai, scope sirf `gmail.send` hai,
> aapka Gmail test user hai, aur `gmail_client_secret.json` folder mein rakh di gayi hai. App **Testing** mein hai,
> kyunke "In production" ke liye Google website ka home page aur privacy policy link maangta hai. Iska matlab: Google
> takreeban **har 7 din** baad login dobara maangega, tab bas `/gmail setup` dobara karna. Aapko sirf **Hissa C** karna hai.

## Hissa A: Google Cloud mein "SAMMI" app banana

1. Browser mein **https://console.cloud.google.com** kholo aur apne Gmail account se login karo.
   Pehli baar terms ka page aaye to padh kar agree karo.
2. **Naya project:** upar bayen taraf project ka naam (ya "Select a project") dabao → **New project**.
   - Project name: `SAMMI` → **Create**. Ban jaye to upar se isi project ko select karo.
3. **Gmail API on karo:** upar search mein `Gmail API` likho → **Gmail API** → **Enable**.
4. **Login screen (Google Auth Platform):** search mein `Google Auth Platform` likho (ya menu: APIs & Services →
   OAuth consent screen) → **Get started**.
   - App name: `SAMMI`
   - User support email: apna Gmail
   - Audience: **External**
   - Contact information: apna Gmail
   - Terms se agree karo → **Create**
5. **Permission (scope):** bayen menu mein **Data Access** → **Add or remove scopes**.
   - Filter mein `gmail.send` likho, aur `.../auth/gmail.send` ("Send email on your behalf") ko tick karo.
   - **Update**, phir neeche **Save**.
   - Koi aur scope add **mat** karna (jaise `gmail.readonly`). SAMMI usko qubool hi nahi karega.
6. **Production mein daalo (zaroori):** bayen menu mein **Audience** → **Publish app** → **Confirm**.
   - Status **"In production"** hona chahiye.
   - Agar "Testing" mein rahe to Google **har 7 din** baad login dobara maangega.
   - Ye app sirf aap use karoge, is liye Google ka review nahi chahiye. Bas login par "unverified" warning aayegi
     (Hissa C mein uska hal hai).
7. **Desktop client banao:** bayen menu mein **Clients** → **Create client**.
   - Application type: **Desktop app**
   - Name: `SAMMI desktop` → **Create**
   - Jo box aaye usme **Download JSON** dabao.

## Hissa B: file SAMMI ke folder mein rakhna

8. Download hui file ka naam kuch aisa hoga: `client_secret_1234...apps.googleusercontent.com.json`.
9. Iska naam badal kar **`gmail_client_secret.json`** karo.
10. Isko SAMMI ke folder mein rakho:
    `C:\Users\Umer\Documents\SAMMI\SAMMI\gmail_client_secret.json`
    - Ye file kisi ko mat bhejna aur chat mein paste mat karna. (Ye `.gitignore` mein hai, kahin upload nahi hogi.)

## Hissa C: SAMMI mein connect karna

11. SAMMI kholo (`pythonw sammi_gui.py`). Agar pehle se chal raha hai to band karke dobara kholo, taake naya code load ho.
12. Type karo: **`/gmail setup`** (ye sirf type karke hota hai, bol kar nahi).
13. Browser mein Google ka page khulega:
    - Apna Gmail account chuno.
    - **"Google hasn't verified this app"** aaye to → **Advanced** → **Go to SAMMI (unsafe)**. Ye warning is liye
      hai ke app aapka apna hai aur Google ne review nahi kiya. Ye normal hai.
    - **"Send email on your behalf"** wala box **tick** karo → **Continue**.
    - Page par likha aayega: "SAMMI: Gmail is connected". Tab band kar do.
    - Ye sab **5 minute** ke andar karna hai, warna dobara `/gmail setup` type karna hoga.
14. SAMMI bolega: "Gmail is connected...". Check karne ke liye type karo **`/gmail status`**.

## Hissa D: pehla test (apne aap ko email)

15. Bolo ya type karo: *"write an email to myself saying this is a test from SAMMI"*.
16. SAMMI email screen par dikhayega aur address maangega. Apna Gmail address **type** karo.
17. Ek card khulega jisme poori email hogi. Padh lo, phir **Send** dabao. Card 0.5 second baad khulta hai.
    - Nahi bhejna ho to **No** ya **Cancel** dabao.
18. Apne Gmail mein Inbox ya Sent folder dekho.

---

## Rozana use

| Kaam | Kaise |
|---|---|
| Nayi email | Bolo/type: "Ali ko chutti ki email likho, main 3 din chutti par hoon" → address type karo → **Send** |
| Saved draft bhejna | "send draft 2" bolo, ya `/draft send 2` type karo → **Send** |
| Drafts dekhna | `/drafts` |
| Gmail hatana | `/gmail disconnect` (Google se bhi login cancel ho jata hai) |

## Agar masla aaye

| SAMMI kya kehta hai | Kya karna hai |
|---|---|
| "The Gmail setup file is missing" | Hissa B dobara dekho: naam bilkul `gmail_client_secret.json` ho aur sahi folder mein ho |
| "not a Google 'Desktop app' client" | Client "Desktop app" type ka banao (Hissa A, step 7) aur JSON dobara download karo |
| "Google gave a different permission" | Sirf `gmail.send` scope rakho, aur login par "Send email" wala box tick karo |
| "sign-in has expired" | `/gmail setup` dobara. Agar har hafte ho raha hai to app "Testing" mein hai: step 6 karo |
| "I do not know if the email was sent" | Pehle Gmail ka Sent folder dekho, phir hi dobara bhejo. SAMMI khud dobara nahi bhejta |

## Privacy, saaf saaf

- Email ka text **Gemini** likhta hai, yani wo Google ke free Gemini tak jata hai (free tier: Google isko apne
  products behtar karne ke liye use kar sakta hai, aur insaan bhi parh sakte hain).
- Bhejte waqt email **Gmail (Google)** ke paas jati hai, jaise aap khud Gmail se bhejte ho.
- Email ka address, subject aur text kabhi **bola nahi jata** aur action log mein bhi nahi likha jata.
  Log mein sirf "send_email:gmail" aur uska nateeja hota hai.
