import time
import requests
import sqlite3
import google.generativeai as genai
import socket

# Ev internetlerinde ve bulut sunucularındaki olası DNS/IPv6 takılmalarını aşan IPv4 sabitlemesi
orig_getaddrinfo = socket.getaddrinfo
def ipv4_only_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    return orig_getaddrinfo(host, port, socket.AF_INET, type, proto, flags)
socket.getaddrinfo = ipv4_only_getaddrinfo

# --- AYARLAR (KENDİ ANAHTARLARINIZI BU TIRNAKLARIN İÇİNE YAZIN) ---
GEMINI_KEY = "AQ.Ab8RN6JLmgr7ZlYcMc8BMVD63kbDZOrgvgZ0lWfN1itQn4xhxw"
TELEGRAM_TOKEN = "8804603334:AAGKyMfFXuVwPgMwMV_ayRI_gZz13Vfve9k"
TELEGRAM_CHAT_ID = "7763584224"

# --- MEDYA VE TARİHSEL DEPREM BİLGİ BANKASI (YAPAY ZEKA HAFIZASI) ---
# Buraya sismologların medyadaki yeni yorumlarını veya geçmiş büyük depremleri istediğiniz zaman ekleyebilirsiniz.
UZMAN_VE_TARIHSEL_HAFIZA = """
- 6 Şubat 2023: Kahramanmaraş Merkezli (Mw 7.8 ve 7.6) depremler Doxy fayı üzerinde büyük kırılma yarattı. Bu bölgedeki (Malatya, Maraş, Adıyaman, Hatay) 4.0-5.0 arası depremler artçı veya stres transferidir.
- Marmara Bölgesi: Uzmanlar (Celal Şengör, Naci Görür) Kuzey Anadolu Fayı'nın adalar kolunda 7.0 üzerinde risk öngörüyor. Çanakkale, Balıkesir hatları kritiktir.
- Batı Anadolu: İzmir ve Manisa graben sistemleri normal faylar nedeniyle sık sık 3.0-5.0 arası deprem fırtınaları üretir.
"""

# 1. BULUT VERİ TABANI ALTYAPISI
def veri_tabani_hazirla():
    conn = sqlite3.connect("bulut_deprem_bankasi.db")
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS depremler (
            id TEXT PRIMARY KEY, tarih TEXT, buyukluk REAL, yer TEXT, derinlik REAL
        )
    """)
    conn.commit()
    conn.close()

# AFAD'dan anlık en kararlı servisle veri çekip depolama
def afad_verilerini_depola():
    base_url = "https://afad.gov.tr"
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        response = requests.get(base_url, headers=headers, timeout=20)
        if response.status_code != 200: 
            return
        
        depremler = response.json()
        if not isinstance(depremler, list): 
            return
            
        conn = sqlite3.connect("bulut_deprem_bankasi.db")
        cursor = conn.cursor()
        
        for deprem in depremler:
            try:
                tarih = deprem.get("eventDate", "")
                buyukluk = float(deprem.get("magnitude", 0))
                yer = deprem.get("location", "Bilinmeyen Yer")
                derinlik = float(deprem.get("depth", 0))
                deprem_id = f"{tarih}-{yer}-{buyukluk}"
                
                cursor.execute(
                    "INSERT OR IGNORE INTO depremler (id, tarih, buyukluk, yer, derinlik) VALUES (?, ?, ?, ?, ?)",
                    (deprem_id, tarih, buyukluk, yer, derinlik)
                )
            except: 
                continue
        conn.commit()
        conn.close()
    except:
        pass

# Veri tabanı ve medya bilgilerini birleştirip yapay zekaya yorumlatma
def sismolog_analizi_uret():
    try:
        conn = sqlite3.connect("bulut_deprem_bankasi.db")
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM depremler")
        toplam_kayit = cursor.fetchone()[0]
        cursor.execute("SELECT tarih, yer, buyukluk FROM depremler ORDER BY buyukluk DESC LIMIT 1")
        en_buyuk = cursor.fetchone()
        cursor.execute("SELECT tarih, yer, buyukluk FROM depremler ORDER BY tarih DESC LIMIT 5")
        son_bes = cursor.fetchall()
        conn.close()
        
        if toplam_kayit == 0:
            return "Henüz bulut veri tabanında analiz edilecek kadar deprem birikmedi."
            
        son_bes_metni = "\n".join([f"- {t} | {y} | Büyüklük: {b}" for t, y, b in son_bes])
        en_buyuk_metni = f"{en_buyuk[0]} tarihinde {en_buyuk[1]} bölgesinde {en_buyuk[2]} büyüklüğünde" if en_buyuk else "Yok"
        
        büyük_rapor_ozeti = (
            f"📊 Bulutta Depolanan Toplam Deprem: {toplam_kayit} adet sarsıntı hafızada.\n"
            f"🚨 En Büyük Sarsıntı: {en_buyuk_metni}\n"
            f"📋 En Son Kaydedilen Sarsıntılar:\n{son_bes_metni}\n\n"
            f"📚 BİLİMSEL VE MEDYATİK ARŞİV BİLGİLERİ:\n{UZMAN_VE_TARIHSEL_HAFIZA}"
        )
        
        genai.configure(api_key=GEMINI_KEY)
        sistem_talimati = (
            "Sen Türkiye jeolojisi ve fay hatları konusunda uzman kıdemli bir sismologsun. "
            "Sana bulutta depolanan güncel deprem verileri ve uzmanların medya görüşleri verilecek. "
            "Bu bilgileri sentezleyerek halkı paniğe sevk etmeden sakin bir dilde Türkçe durum analizi yaz."
        )
        model = genai.GenerativeModel(model_name="gemini-1.5-flash", system_instruction=sistem_talimati)
        response = model.generate_content(f"Şu sismik verileri hafıza ile sentezleyip yorumla:\n\n{büyük_rapor_ozeti}")
        return f"📱 DEPREM BULUT RAPORU (2026)\n📊 Toplam Veri: {toplam_kayit}\n\n🤖 YAPAY ZEKA SİSMOLOG ANALİZİ:\n{response.text}"
    except Exception as e:
        return f"Yapay zeka analiz hatası oluştu: {e}"

# 2. TELEGRAM CEVAP MOTORU
def telegram_komutlari_dinle():
    url = f"https://telegram.org{TELEGRAM_TOKEN}/getUpdates"
    offset = None
    while True:
        try:
            # Arka planda sürekli AFAD'dan yeni depremleri çekip hafızaya ekler
            afad_verilerini_depola()
            
            # Telefonunuzdan gelen mesajları dinler
            params = {"timeout": 10, "offset": offset}
            response = requests.get(url, params=params, timeout=15).json()
            
            if "result" in response:
                for update in response["result"]:
                    offset = update["update_id"] + 1
                    if "message" in update and "text" in update["message"]:
                        chat_id = str(update["message"]["chat"]["id"])
                        gelen_metin = update["message"]["text"].strip()
                        
                        # Sadece size cevap versin (Güvenlik kilidi)
                        if chat_id == TELEGRAM_CHAT_ID:
                            send_url = f"https://telegram.org{TELEGRAM_TOKEN}/sendMessage"
                            
                            if gelen_metin == "/analiz":
                                requests.post(send_url, json={"chat_id": chat_id, "text": "⏳ Bulut veri tabanı inceleniyor, sismolog raporu hazırlanıyor..."})
                                analiz_sonucu = sismolog_analizi_uret()
                                # Uzun mesajları bölerek gönderme garantisi
                                if len(analiz_sonucu) > 4000:
                                    requests.post(send_url, json={"chat_id": chat_id, "text": analiz_sonucu[:4000]})
                                    requests.post(send_url, json={"chat_id": chat_id, "text": analiz_sonucu[4000:]})
                                else:
                                    requests.post(send_url, json={"chat_id": chat_id, "text": analiz_sonucu})
                                
                            elif gelen_metin == "/durum":
                                conn = sqlite3.connect("bulut_deprem_bankasi.db")
                                c = conn.cursor()
                                c.execute("SELECT COUNT(*) FROM depremler")
                                adet = c.fetchone()[0]
                                conn.close()
                                requests.post(send_url, json={"chat_id": chat_id, "text": f"📦 Bulut veri tabanında şu an {adet} adet deprem güvenle saklanıyor."})
        except:
            pass
        time.sleep(5)

if __name__ == "__main__":
    veri_tabani_hazirla()
    print("☁️ Bulut Deprem Takip Robotu Aktif. Telegram komutları bekleniyor...")
    telegram_komutlari_dinle()
