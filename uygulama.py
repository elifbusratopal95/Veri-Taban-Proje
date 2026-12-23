import os
from datetime import date
from flask import Flask, render_template, request, session, redirect
import pyodbc
from werkzeug.security import check_password_hash
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash


klasor = os.path.dirname(os.path.abspath(__file__))

app = Flask(
    __name__,
    template_folder=klasor,
    static_folder=os.path.join(klasor, "Static"),
    static_url_path="/static"
)

app.secret_key = "patili_yuvalar_gizli_anahtar"

def veritabani_baglantisi():
    return pyodbc.connect(
        "DRIVER={ODBC Driver 17 for SQL Server};"
        "SERVER=ELIF\\SQLEXPRESS;"
        "DATABASE=HayvanSahiplendirmeDB;"
        "Trusted_Connection=yes;"
    )

@app.route("/")
def anasayfa():
    baglanti = veritabani_baglantisi()
    cursor = baglanti.cursor()

    cursor.execute("""
        SELECT
            I.IlanID,
            I.IlanBasligi,
            I.IlanAciklamasi,
            H.HayvanAdi,
            H.HayvanCins,
            H.Cinsiyet,
            T.TurAdi,
            S.SehirAdi,
            F.FotografYolu
        FROM Ilanlar I
        INNER JOIN Hayvanlar H ON I.HayvanID = H.HayvanID
        INNER JOIN HayvanTurleri T ON H.TurID = T.TurID
        INNER JOIN Sehirler S ON I.SehirID = S.SehirID
        OUTER APPLY (
            SELECT TOP 1 FotografYolu
            FROM HayvanFotograflari
            WHERE IlanID = I.IlanID
            ORDER BY FotografID
        ) F
        WHERE I.Durum = N'Aktif'
        ORDER BY I.IlanTarihi DESC
    """)

    ilanlar = cursor.fetchall()
    cursor.close()
    baglanti.close()

    return render_template("webSite.html", ilanlar=ilanlar)

@app.route("/giris", methods=["GET", "POST"])
def giris():
    if request.method == "POST":
        eposta = request.form["Eposta"]
        sifre = request.form["Sifre"]

        baglanti = veritabani_baglantisi()
        cursor = baglanti.cursor()

        cursor.execute("""
            SELECT KullaniciID, AdSoyad, Sifre
            FROM Kullanicilar
            WHERE Eposta = ?
        """, (eposta,))

        kullanici = cursor.fetchone()

        cursor.close()
        baglanti.close()

        if kullanici and check_password_hash(kullanici[2], sifre):
            session["KullaniciID"] = kullanici[0]
            session["AdSoyad"] = kullanici[1]
            return redirect("/")

        return render_template("Giris.html", hata="E-posta veya şifre hatali!")

    return render_template("Giris.html")


@app.route("/uye-ol", methods=["GET", "POST"])
def uye_ol():

    if request.method == "POST":

        adsoyad = request.form["AdSoyad"]
        eposta = request.form["Eposta"]
        telefon = request.form["Telefon"]
        sifre = request.form["Sifre"]

        sifre_hash = generate_password_hash(sifre)

        baglanti = veritabani_baglantisi()
        cursor = baglanti.cursor()

        cursor.execute(
            "SELECT KullaniciID FROM Kullanicilar WHERE Eposta = ?",
            (eposta,)
        )

        if cursor.fetchone():
            cursor.close()
            baglanti.close()
            return render_template(
                "uye_ol.html",
                hata="Bu e-posta adresi zaten kayıtlı!"
            )

        cursor.execute("""
            INSERT INTO Kullanicilar
            (AdSoyad, Eposta, Telefon, Sifre, rol)
            VALUES (?, ?, ?, ?, ?)
        """, (adsoyad, eposta, telefon, sifre_hash, "Kullanici"))

        baglanti.commit()
        cursor.close()
        baglanti.close()

        return render_template(
            "uye_ol.html",
            mesaj="Kaydınız başarıyla oluşturuldu!"
        )

    return render_template("uye_ol.html")

@app.route("/ilan-sil/<int:ilan_id>", methods=["POST"])
def ilan_sil(ilan_id):

    if "KullaniciID" not in session:
        return redirect("/giris")

    baglanti = veritabani_baglantisi()
    cursor = baglanti.cursor()

    cursor.execute("""
        UPDATE Ilanlar
        SET Durum = N'Pasif'
        WHERE IlanID = ? AND KullaniciID = ?
    """, (ilan_id, session["KullaniciID"]))

    baglanti.commit()
    cursor.close()
    baglanti.close()

    return redirect("/")

@app.route("/ilan-olustur", methods=["GET", "POST"])
def ilan_olustur():

    if "KullaniciID" not in session:
        return redirect("/giris")

    if request.method == "POST":

        hayvan_adi = request.form["HayvanAdi"]
        tur_id = request.form["TurID"]
        cinsiyet = request.form["Cinsiyet"]
        yas = request.form["Yas"]
        sehir = request.form["Sehir"]
        aciklama = request.form["Aciklama"]

        if yas:
            aciklama += "\nYaş: " + yas

        baglanti = veritabani_baglantisi()
        cursor = baglanti.cursor()

        cursor.execute(
            "SELECT SehirID FROM Sehirler WHERE SehirAdi = ?", # Şehri bul
            (sehir,)
        )
        sehir_sonuc = cursor.fetchone()

        if not sehir_sonuc:
            cursor.execute(
                "INSERT INTO Sehirler (SehirAdi) VALUES (?)",
                (sehir,)
            )
            cursor.execute(
                "SELECT SehirID FROM Sehirler WHERE SehirAdi = ?",
                (sehir,)
            )
            sehir_sonuc = cursor.fetchone()

        sehir_id = sehir_sonuc[0]

        cursor.execute("""
            INSERT INTO Hayvanlar
            (TurID, HayvanAdi, Cinsiyet, Aciklama)
            OUTPUT INSERTED.HayvanID
            VALUES (?, ?, ?, ?)
        """, (tur_id, hayvan_adi, cinsiyet, aciklama))

        hayvan_id = cursor.fetchone()[0]

        cursor.execute("""
            INSERT INTO Ilanlar
            (KullaniciID, HayvanID, SehirID, IlanBasligi,
             IlanAciklamasi, Durum)
            OUTPUT INSERTED.IlanID
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            session["KullaniciID"],
            hayvan_id,
            sehir_id,
            hayvan_adi + " sahiplendiriliyor",
            aciklama,
            "Aktif"
        ))

        ilan_id = cursor.fetchone()[0]

        fotograf = request.files.get("Fotograf")

        if fotograf and fotograf.filename:
            yukleme_klasoru = os.path.join(klasor, "Static", "uploads")
            os.makedirs(yukleme_klasoru, exist_ok=True)

            dosya_adi = secure_filename(fotograf.filename)
            fotograf_yolu = os.path.join(yukleme_klasoru, dosya_adi)
            fotograf.save(fotograf_yolu)

            veritabani_yolu = "uploads/" + dosya_adi

            cursor.execute("""
                INSERT INTO HayvanFotograflari
                (IlanID, FotografYolu)
                VALUES (?, ?)
            """, (ilan_id, veritabani_yolu))

        baglanti.commit()
        cursor.close()
        baglanti.close()

        return redirect("/")

    return render_template("ilan_olustur.html")

if __name__ == "__main__":
    app.run(debug=True)


   


