[app]

# Uygulama Başlığı ve Paket Bilgileri
title = Tercüman
package.name = tercuman
package.domain = org.sabrierkin

# Kaynak Dosya Ayarları
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,po,xml
version = 1.0.0
icon.filename = %(source.dir)s/tercuman.png

# Gerekli Python Kütüphaneleri
requirements = hostpython3==3.11.5,python3==3.11.5,kivy==2.3.0,requests,certifi
# Ekran Yönü ve Görünüm
orientation = portrait
fullscreen = 0

# Android İzinleri (İnternet çevirisi + Android 10/11/13+ Depolama Erişimi)
android.permissions = INTERNET,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,MANAGE_EXTERNAL_STORAGE

# Android SDK / NDK Ayarları (GitHub Actions ve güncel Buildozer uyumlu)
android.api = 33
android.minapi = 21
# (int) Android NDK version to use
android.ndk = 25b

# (str) Android NDK directory (if empty, it will be automatically downloaded.)
#android.ndk_path = /usr/local/lib/android/sdk/ndk/27.3.13750724

android.accept_sdk_license = True
android.archs = arm64-v8a

# Uygulama Açılışında Ağ ve Dosya İzinleri İçin Gerekli
android.allow_backup = True
p4a.branch = release-2024.01.21

[buildozer]

# Hata ayıklama çıktı seviyesi (2 = detaylı log)
log_level = 2
warn_on_root = 1
