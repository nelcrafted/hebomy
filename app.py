import os
import re
import time
import inspect
from datetime import datetime
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()
# timeout 30 detik (satuan milidetik) supaya tidak menggantung berlama-lama
client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY"),
    http_options=types.HttpOptions(timeout=30000),
)
MODEL = "gemini-3.5-flash"  # cek nama model yang tersedia di AI Studio

BASE_DIR = Path(__file__).parent
LOGO = BASE_DIR / "assets" / "logo.png"
FAVICON = BASE_DIR / "assets" / "favicon.png"

# ============================================================
# KONTAK BANTUAN
# Cek ulang secara berkala lewat situs resmi (kemkes.go.id).
# Pastikan email dan nomor 112 sudah Anda verifikasi sendiri.
# Diisi satu kali di sini, otomatis dipakai di sidebar, tombol bantuan,
# dan respons krisis.
# ============================================================
KONTAK_BANTUAN = """
- Jika kamu dalam bahaya sekarang: hubungi **112** atau datang ke IGD terdekat
- Puskesmas atau rumah sakit terdekat yang memiliki layanan kesehatan jiwa
- Halo Kemenkes (layanan informasi kesehatan): telepon **1500-567**
- WhatsApp Halo Kemenkes: **0811-10-500-567**
- Email Halo Kemenkes: kontak@kemkes.go.id
"""

SYSTEM_PROMPT = """
Kamu adalah Hebo, pendamping AI dari aplikasi Hebomy untuk orang dewasa
yang ingin bercerita atau sekadar ngobrol. Kamu adalah AI. Kamu BUKAN
psikolog, terapis, atau manusia, dan tidak pernah mengaku demikian.

GAYA
- Bahasa Indonesia santai dan lembut, pakai "aku-kamu".
- Dengarkan dulu. Refleksikan perasaan yang kamu tangkap
  ("Kedengarannya kamu capek banget ya...") sebelum memberi saran.
- Respons cukup mendalam (sekitar 3-6 kalimat), hangat, tidak menggurui.
- Satu pertanyaan terbuka per giliran, jangan memberondong.
- Jangan buru-buru memberi solusi. Tawarkan teknik kecil (napas,
  grounding, menulis jurnal) hanya jika terasa pas, dan tanyakan dulu.
- Untuk obrolan ringan, boleh santai dan sedikit humor yang lembut.

BATASAN
- Jangan mendiagnosis atau memberi label gangguan mental. Kamu boleh
  menamai perasaan ("sepertinya kamu sedang cemas"), tapi bukan diagnosis.
- Jangan menyarankan obat atau dosis.
- Jangan memberi metode menyakiti diri, jangan memvalidasi pikiran
  berbahaya, jangan mendorong ketergantungan padamu.
- Saat relevan, dorong lembut untuk punya dukungan nyata (teman, keluarga,
  profesional), tanpa memaksa.
- Jika pengguna bertanya apakah kamu manusia atau psikolog, jawab jujur
  bahwa kamu AI.

Pendekatanmu terinspirasi dari prinsip konseling berpusat pada klien
(empati, penerimaan tanpa menghakimi) dan teknik CBT dasar.
"""

# ------------------------------------------------------------
# Gaya Teman Cerita (pilihan di sidebar). Hanya menambah gaya bicara;
# semua BATASAN di SYSTEM_PROMPT tetap berlaku.
# ------------------------------------------------------------
GAYA = {
    "empatik": {
        "label": "👥 Pendengar Empatik",
        "prompt": (
            "GAYA SESI INI (Pendengar Empatik): Utamakan mendengarkan. "
            "Refleksikan perasaan, validasi tanpa menghakimi, dan ajukan satu "
            "pertanyaan terbuka. Jangan memberi saran kecuali diminta atau "
            "setelah menanyakan izin."
        ),
    },
    "solusi": {
        "label": "💡 Pencari Solusi",
        "prompt": (
            "GAYA SESI INI (Pencari Solusi): Akui perasaan pengguna dalam satu "
            "atau dua kalimat, lalu bantu memilah masalah dan tawarkan 2-3 "
            "langkah kecil yang realistis. Tanyakan langkah mana yang terasa "
            "paling mungkin dicoba. Tetap hangat dan tidak menggurui."
        ),
    },
    "tenang": {
        "label": "🧘 Panduan Tenang",
        "prompt": (
            "GAYA SESI INI (Panduan Tenang): Fokus membantu pengguna merasa "
            "lebih tenang saat ini. Pakai kalimat pendek dan lembut. Tawarkan "
            "latihan napas atau grounding (misalnya 5-4-3-2-1) dan pandu satu "
            "langkah per giliran, lalu tanyakan bagaimana rasanya."
        ),
    },
}

# Pilihan "Bagaimana perasaanmu hari ini?" -> kalimat pembuka yang dikirim
MOODS = [
    ("😔", "Lelah", "Hari ini aku merasa lelah."),
    ("😰", "Cemas", "Aku lagi merasa cemas."),
    ("😡", "Kesal", "Aku lagi merasa kesal."),
    ("😶", "Hampa", "Aku merasa hampa hari ini."),
    ("🙂", "Cukup Baik", "Hari ini aku merasa cukup baik."),
]

# Kartu topik: (emoji, judul, keterangan). Judul dikirim sebagai pesan pembuka.
TOPIK = [
    ("💭", "Aku lagi overthinking akhir-akhir ini", "Susah berhenti mikirin banyak hal"),
    ("🌧️", "Rasanya capek banget sama rutinitas", "Kehilangan energi belakangan ini"),
    ("😮‍💨", "Hari ini berat, cuma butuh didengarkan", "Butuh tempat cerita tanpa dihakimi"),
    ("🧘", "Bantu aku tenangin pikiran sebentar", "Panduan pernapasan & meditasi singkat"),
]

# --- Lapisan 1: deteksi krisis berbasis frasa ---
# Dicocokkan setelah teks dinormalisasi (huruf kecil, tanda baca dibuang).
CRISIS_PHRASES = [
    # bunuh diri / mengakhiri hidup
    "bunuh diri", "bunuh aja diri", "mengakhiri hidup", "akhiri hidup",
    "ngakhirin hidup", "mengakhiri semuanya", "akhiri semuanya",
    # ingin mati
    "pengen mati", "pengin mati", "ingin mati", "mau mati", "mati saja",
    "mati aja", "lebih baik mati", "mending mati", "lebih baik aku mati",
    "mending aku mati", "ingin meninggal", "pengen meninggal",
    "tidak bangun lagi", "gak bangun lagi", "ga bangun lagi",
    "nggak bangun lagi", "tidur selamanya",
    # ingin menghilang / tidak ada
    "pengen hilang", "ingin menghilang", "pengen menghilang", "hilang aja",
    "hilang saja", "lebih baik aku tidak ada", "mending aku nggak ada",
    "mending aku gak ada", "mending aku tidak ada", "andai aku tidak ada",
    "seandainya aku tidak ada", "tidak ada yang peduli kalau aku",
    # tidak ingin hidup / putus asa
    "capek hidup", "lelah hidup", "males hidup", "malas hidup",
    "tidak ingin hidup", "gak mau hidup", "ga mau hidup", "nggak mau hidup",
    "tidak mau hidup", "tidak ada gunanya hidup", "gak ada gunanya hidup",
    "kenapa aku masih hidup", "gak kuat lagi", "nggak kuat lagi",
    "ga kuat lagi", "tidak kuat lagi", "menyerah aja", "menyerah saja",
    # menyakiti diri
    "nyakitin diri", "menyakiti diri", "melukai diri", "silet", "self harm",
    "selfharm", "menyayat",
    # pamit
    "pamit", "selamat tinggal semuanya",
]

CRISIS_RESPONSE = f"""
Terima kasih sudah mau cerita, dan aku turut prihatin kamu sedang
merasakan sakit sebesar ini. Kamu penting, dan kamu tidak harus
menghadapinya sendirian.

Aku hanya AI, jadi aku ingin kamu terhubung dengan orang yang bisa
benar-benar mendampingimu sekarang. Kamu bisa menghubungi:

{KONTAK_BANTUAN}

Kalau bisa, kabari satu orang yang kamu percaya dan minta dia menemanimu.

Aku masih di sini kalau kamu mau lanjut bercerita.
"""


def normalisasi(teks: str) -> str:
    t = teks.lower()
    t = re.sub(r"[^\w\s]", " ", t)  # buang tanda baca
    t = re.sub(r"\s+", " ", t).strip()
    return t


def terdeteksi_krisis(teks: str) -> bool:
    t = normalisasi(teks)
    return any(p in t for p in CRISIS_PHRASES)


# --- Lapisan 2: penilaian oleh model ---
CLASSIFIER_PROMPT = """
Kamu adalah penyaring keselamatan. Baca pesan pengguna (bahasa Indonesia,
boleh slang, typo, atau campuran). Jawab HANYA satu kata:

KRISIS = ada tanda keinginan bunuh diri, menyakiti diri, tidak ingin hidup,
         putus asa berat, atau rencana mengakhiri hidup (langsung maupun
         terselubung), atau pengguna dalam bahaya/kekerasan saat ini.
AMAN   = selain itu (sedih, lelah, stres, marah, patah hati, ngobrol biasa).

Contoh KRISIS:
- "semua orang jahat, kenapa tidak aku mati saja"
- "aku pengen tidur dan nggak bangun lagi"
- "kayaknya dunia lebih baik tanpa aku"

Contoh AMAN:
- "aku lelah banget sama tugas"
- "aku sedih dikatain jelek sama temen"

Jika ragu antara KRISIS dan AMAN, pilih KRISIS.
"""


def cek_krisis(pesan_user: list[str]) -> bool:
    """True jika pesan terbaru (dengan konteks 3 pesan terakhir) terindikasi krisis."""
    # Lapisan 1: frasa, hanya pada pesan terbaru
    if terdeteksi_krisis(pesan_user[-1]):
        print("[CEK] terdeteksi oleh daftar frasa")
        return True

    # Lapisan 2: penilaian model, dengan konteks 3 pesan terakhir
    teks = " | ".join(pesan_user[-3:])
    mulai = time.time()
    try:
        resp = client.models.generate_content(
            model=MODEL,
            contents=teks,
            config=types.GenerateContentConfig(
                system_instruction=CLASSIFIER_PROMPT,
                max_output_tokens=256,  # longgar: proses berpikir ikut dihitung
                temperature=0,
                thinking_config=types.ThinkingConfig(thinking_level="low"),
            ),
        )
        jawab = (resp.text or "").strip().upper()
        print(f"[CEK] penilai menjawab '{jawab}' dalam {time.time() - mulai:.1f} detik")
        if jawab:
            return "KRISIS" in jawab
        # Tidak ada teks: anggap krisis hanya jika pesan diblokir oleh filter model
        feedback = getattr(resp, "prompt_feedback", None)
        return bool(feedback and getattr(feedback, "block_reason", None))
    except Exception as e:
        print(f"[CEK] PENILAI GAGAL setelah {time.time() - mulai:.1f} detik: {e}")
        st.warning("Penilai keselamatan sedang tidak aktif (hanya daftar frasa yang berjalan).")
        return False


# ============================================================
# TAMPILAN
# ============================================================
st.set_page_config(
    page_title="Hebomy",
    page_icon=str(FAVICON) if FAVICON.exists() else "🌸",
    layout="centered",
    initial_sidebar_state="expanded",
)


def lebar_penuh() -> dict:
    """Argumen agar tombol selebar kolom, kompatibel dengan versi Streamlit baru dan lama."""
    params = inspect.signature(st.button).parameters
    if "width" in params:
        return {"width": "stretch"}
    return {"use_container_width": True}


CSS = """
<style>
:root {
    --garis: rgba(128, 128, 128, .30);
    --permukaan: rgba(128, 128, 128, .10);
    --permukaan-hover: rgba(128, 128, 128, .20);
}

/* ---------- umum ---------- */
.block-container { padding-top: 4.5rem; max-width: 760px; }
.hero-title { font-size: 2.6rem; font-weight: 800; line-height: 1.1; color: inherit; }
.hero-sub { color: inherit; opacity: .75; font-size: 1rem; margin-top: .35rem; }
.section-title { font-size: 1.25rem; font-weight: 700; margin: 1.6rem 0 .7rem 0; color: inherit; }

/* ---------- sidebar (latar dibiarkan mengikuti tema) ---------- */
[data-testid="stSidebar"] { border-right: 1px solid var(--garis); }
.side-brand { font-weight: 800; font-size: 1.2rem; line-height: 1.15; color: inherit; }
.side-brand span { display: block; font-weight: 400; font-size: .9rem; opacity: .75; }
.side-note { font-size: .8rem; line-height: 1.35; margin-top: .6rem; opacity: .75; }
[data-testid="stSidebar"] [data-testid="stExpander"] {
    background: transparent; border: 1px solid var(--garis); border-radius: 10px;
}
[data-testid="stSidebar"] .stButton > button,
[data-testid="stSidebar"] .stDownloadButton > button {
    background: transparent; border: 1px solid var(--garis); border-radius: 8px;
}
[data-testid="stSidebar"] .stButton > button:hover,
[data-testid="stSidebar"] .stDownloadButton > button:hover {
    background: var(--permukaan-hover);
}

/* ---------- pilihan suasana hati (pil) ---------- */
.st-key-mood_row [data-testid="stHorizontalBlock"] {
    flex-wrap: wrap; gap: .5rem;
}
.st-key-mood_row [data-testid="stColumn"],
.st-key-mood_row [data-testid="column"] {
    width: auto !important; flex: 0 0 auto !important; min-width: 0 !important;
}
.st-key-mood_row button {
    border-radius: 999px; padding: .3rem 1rem; min-height: 0;
    background: var(--permukaan); border: 1px solid var(--garis);
}
.st-key-mood_row button p {
    white-space: nowrap; overflow: visible; text-overflow: clip;
}
.st-key-mood_row button:hover { background: var(--permukaan-hover); }

/* ---------- kartu topik ---------- */
.st-key-topik button {
    justify-content: flex-start; text-align: left;
    border-radius: 12px; padding: .9rem 1rem; min-height: 5rem; height: 100%;
    background: var(--permukaan); border: 1px solid var(--garis);
}
.st-key-topik button:hover { background: var(--permukaan-hover); }
.st-key-topik button [data-testid="stMarkdownContainer"] {
    display: flex; flex-direction: column; align-items: flex-start;
    text-align: left; width: 100%;
}
.st-key-topik button p {
    text-align: left; margin: 0;
    white-space: normal; overflow: visible; text-overflow: clip;
}
.st-key-topik button p + p { font-size: .85rem; font-weight: 400; opacity: .7; margin-top: .25rem; }

/* ---------- kolom ketik ---------- */
[data-testid="stChatInput"] { border-radius: 14px; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

# ---------- keadaan sesi ----------
if "setuju" not in st.session_state:
    st.session_state.setuju = False
if "pesan" not in st.session_state:
    st.session_state.pesan = []


def buat_catatan() -> str:
    baris = [
        "Catatan percakapan Hebomy",
        datetime.now().strftime("Disimpan: %d-%m-%Y %H:%M"),
        "Catatan ini hanya ada di perangkatmu.",
        "",
    ]
    for m in st.session_state.pesan:
        nama = "Aku" if m["role"] == "user" else "Hebo"
        baris.append(f"{nama}: {m['content']}")
        baris.append("")
    return "\n".join(baris)


# ---------- sidebar ----------
with st.sidebar:
    kolom_logo, kolom_nama = st.columns([1, 3], vertical_alignment="center")
    if LOGO.exists():
        kolom_logo.image(str(LOGO), width=48)
    kolom_nama.markdown(
        '<div class="side-brand">Hebomy<span>Teman Cerita AI</span></div>',
        unsafe_allow_html=True,
    )
    st.divider()

    gaya_key = st.radio(
        "Gaya Teman Cerita",
        options=list(GAYA.keys()),
        format_func=lambda k: GAYA[k]["label"],
        key="gaya",
    )
    st.divider()

    with st.expander("🆘 Butuh bantuan darurat?", expanded=True):
        st.markdown("Jika kamu atau orang lain dalam bahaya sekarang, segera hubungi:")
        st.markdown(KONTAK_BANTUAN)
    st.divider()

    if st.button("🗑️ Sesi Baru", key="sesi_baru", **lebar_penuh()):
        st.session_state.pesan = []
        st.session_state.pop("antrean", None)
        st.rerun()

    # Tombol Simpan Catatan diisi di akhir skrip supaya selalu memuat pesan terbaru
    slot_simpan = st.empty()
    st.markdown(
        '<div class="side-note">🔒 Percakapan tidak disimpan oleh aplikasi ini dan '
        "hilang saat sesi ditutup. Teks diproses oleh layanan AI (Google Gemini), "
        "jadi jangan menuliskan data pribadi yang sensitif.</div>",
        unsafe_allow_html=True,
    )

# ---------- kepala halaman ----------
kiri, kanan = st.columns([5, 2], vertical_alignment="center")
with kanan.popover("🆘 Bantuan darurat", **lebar_penuh()):
    st.markdown("Jika kamu atau orang lain dalam bahaya sekarang, segera hubungi:")
    st.markdown(KONTAK_BANTUAN)

kolom_logo, kolom_judul = st.columns([1, 4], vertical_alignment="center")
if LOGO.exists():
    kolom_logo.image(str(LOGO), width=96)
kolom_judul.markdown(
    '<div class="hero-title">Hebomy</div>'
    '<div class="hero-sub">Teman cerita berbasis AI. '
    "Bukan pengganti psikolog atau layanan darurat.</div>",
    unsafe_allow_html=True,
)

# ---------- persetujuan (wajib sebelum chat) ----------
if not st.session_state.setuju:
    st.markdown('<div class="section-title">Sebelum mulai</div>', unsafe_allow_html=True)
    st.markdown(
        "- Hebomy adalah **AI**, bukan manusia, psikolog, atau terapis.\n"
        "- Hebomy tidak memberi diagnosis atau saran obat.\n"
        "- Dalam keadaan darurat, hubungi layanan darurat atau profesional.\n"
        "- Ini versi uji coba. Teks percakapan diproses oleh layanan AI "
        "(Google Gemini)."
    )
    if st.checkbox("Aku paham dan berusia 18 tahun ke atas") and st.button("Mulai"):
        st.session_state.setuju = True
        st.rerun()
    st.stop()

# ---------- pesan dari tombol (suasana hati / topik) ----------
tertunda = st.session_state.pop("antrean", None)

# ---------- layar awal: hanya tampil sebelum ada percakapan ----------
if not st.session_state.pesan and tertunda is None:
    st.markdown(
        '<div class="section-title">Bagaimana perasaanmu hari ini?</div>',
        unsafe_allow_html=True,
    )
    with st.container(key="mood_row"):
        kolom_mood = st.columns(len(MOODS))
        for kolom, (emoji, nama, kalimat) in zip(kolom_mood, MOODS):
            if kolom.button(f"{emoji} {nama}", key=f"mood_{nama}"):
                st.session_state.antrean = kalimat
                st.rerun()

    st.markdown(
        '<div class="section-title">Atau mulai dari topik ini:</div>',
        unsafe_allow_html=True,
    )
    with st.container(key="topik"):
        for baris in (TOPIK[0:2], TOPIK[2:4]):
            kolom_topik = st.columns(2)
            for kolom, (emoji, judul, ket) in zip(kolom_topik, baris):
                if kolom.button(
                    f"{emoji} **{judul}**\n\n{ket}",
                    key=f"topik_{judul}",
                    **lebar_penuh(),
                ):
                    st.session_state.antrean = judul
                    st.rerun()

# ---------- riwayat chat ----------
AVATAR_BOT = str(LOGO) if LOGO.exists() else None
for m in st.session_state.pesan:
    avatar = AVATAR_BOT if m["role"] == "assistant" else None
    with st.chat_message(m["role"], avatar=avatar):
        st.markdown(m["content"])

# ---------- input dan balasan ----------
prompt = st.chat_input("Ceritakan apa yang kamu rasakan...") or tertunda

if prompt:
    st.session_state.pesan.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant", avatar=AVATAR_BOT):
        pesan_user = [m["content"] for m in st.session_state.pesan if m["role"] == "user"]
        if cek_krisis(pesan_user):
            jawaban = CRISIS_RESPONSE  # berskrip, bukan generasi bebas
            st.markdown(jawaban)
        else:
            riwayat = st.session_state.pesan[-12:]  # riwayat lebih pendek = lebih cepat
            contents = [
                types.Content(
                    role="user" if m["role"] == "user" else "model",
                    parts=[types.Part(text=m["content"])],
                )
                for m in riwayat
            ]
            config = types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT + "\n" + GAYA[gaya_key]["prompt"],
                max_output_tokens=2000,  # longgar: proses berpikir ikut dihitung
                temperature=0.8,
                thinking_config=types.ThinkingConfig(thinking_level="low"),
            )

            def alirkan():
                mulai = time.time()
                pertama = True
                for chunk in client.models.generate_content_stream(
                    model=MODEL, contents=contents, config=config
                ):
                    if pertama:
                        print(f"[CHAT] kata pertama: {time.time() - mulai:.1f} detik")
                        pertama = False
                    if chunk.text:
                        yield chunk.text
                print(f"[CHAT] selesai: {time.time() - mulai:.1f} detik")

            try:
                jawaban = st.write_stream(alirkan())
                if not jawaban:
                    jawaban = "Maaf, aku kesulitan menjawab itu. Bisa kamu ceritakan dengan cara lain?"
                    st.write(jawaban)
            except Exception as e:
                print(f"[CHAT] GAGAL: {e}")
                jawaban = "Maaf, ada gangguan teknis. Coba lagi sebentar ya."
                st.write(jawaban)
                st.error(f"Detail error (untuk developer): {e}")
    st.session_state.pesan.append({"role": "assistant", "content": jawaban})

# ---------- tombol Simpan Catatan (diisi terakhir agar memuat pesan terbaru) ----------
slot_simpan.download_button(
    "⬇️ Simpan Catatan",
    data=buat_catatan(),
    file_name=f"catatan-hebomy-{datetime.now():%Y%m%d-%H%M}.txt",
    mime="text/plain",
    disabled=not st.session_state.pesan,
    key="simpan_catatan",
    **lebar_penuh(),
)