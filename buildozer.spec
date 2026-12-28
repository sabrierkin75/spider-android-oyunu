[app]
title = Tercüman
package.name = tercuman
package.domain = org.sabrierkin

source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,po,xml
# Proje dizininde setup.py algılanması için şu satırın önündeki '#' işaretini kaldırın veya ekleyin:
android.ignore_setup_py = True
icon.filename = %(source.dir)s/tercuman.png
version = 1.0.0
# Gerekli paketleri ekleyin
requirements = python3,kivy==2.3.0,deep-translator,requests,beautifulsoup4,soupsieve,urllib3,certifi,charset-normalizer,idna,pyjnius,android

orientation = portrait
osx.python_version = 3
osx.kivy_version = 2.3.0
fullscreen = 0
android.api = 33
android.minapi = 24
android.ndk = 25b
android.accept_sdk_license = True
android.archs = arm64-v8a,armeabi-v7a

# Uygulama Açılışında Ağ ve Dosya İzinleri İçin Gerekli
android.allow_backup = True
p4a.branch = master
# Sanal makinedeki NDK 27 sürümünün kararlı çalışması için API hedefini yükseltin
android.ndk_api = 21
# Gradle'ın modern AndroidX kütüphanelerini yükleyebilmesi için bu değeri kesinlikle 1 yapın
android.enable_androidx = 1
# Başındaki # işaretini kaldırın ve sürümü sabitleyin:
android.skip_update = True
android.build_tools = 34.0.0
android.sdk_buildtools_source = cmdline-tools
android.permissions = INTERNET,ACCESS_NETWORK_STATE,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,MANAGE_EXTERNAL_STORAGE,READ_MEDIA_IMAGES
