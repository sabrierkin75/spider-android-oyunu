[app]

# Uygulama Başlığı ve Paket Bilgileri
title = Tercüman
package.name = tercuman
package.domain = org.sabrierkin

# Kaynak Dosya Ayarları (tercuman.py dosyasını main.py olarak adlandırın)
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,po,xml
version = 1.0

# Gerekli Python Kütüphaneleri (deep_translator ve alt bağımlılıkları dahil)
requirements = python3,kivy==2.3.0,deep-translator,requests,beautifulsoup4,soupsieve,urllib3,certifi,charset-normalizer,idna,pyjnius,android

# Ekran Yönü ve Görünüm
orientation = portrait
fullscreen = 0

# Android İzinleri (İnternet çevirisi + Android 10/11/13+ Depolama Erişimi)
android.permissions = INTERNET,ACCESS_NETWORK_STATE,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,MANAGE_EXTERNAL_STORAGE,READ_MEDIA_IMAGES

# Android SDK / NDK Ayarları (GitHub Actions ve güncel Buildozer uyumlu)
android.api = 33
android.minapi = 24
android.ndk = 25b
android.accept_sdk_license = True
android.archs = arm64-v8a,armeabi-v7a

# Uygulama Açılışında Ağ ve Dosya İzinleri İçin Gerekli
android.allow_backup = True
p4a.branch = master

[buildozer]

# Hata ayıklama çıktı seviyesi (2 = detaylı log)
log_level = 2
warn_on_root = 1
