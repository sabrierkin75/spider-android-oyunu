[app]
title = Medya Studyosu
package.name = medyastudyosu
package.domain = org.sabrierkin

source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json
# Proje dizininde setup.py algılanması için şu satırın önündeki '#' işaretini kaldırın veya ekleyin:
android.ignore_setup_py = True
icon.filename = %(source.dir)s/medyastudyo.png
version = 1.0.15
# Gerekli paketleri ekleyin (ffpyplayer video->png için yerleşik FFmpeg sağlar)
requirements = python3,kivy==2.3.0,pyjnius,android,numpy,pillow,opencv,ffpyplayer

orientation = portrait
fullscreen = 1
android.archs = arm64-v8a
android.allow_backup = True
android.api = 33
android.minapi = 21
# Sanal makinedeki NDK 27 sürümünün kararlı çalışması için API hedefini yükseltin
android.ndk_api = 21
# Gradle'ın modern AndroidX kütüphanelerini yükleyebilmesi için bu değeri kesinlikle 1 yapın
android.enable_androidx = 1
# Başındaki # işaretini kaldırın ve sürümü sabitleyin:
android.skip_update = True
android.build_tools = 34.0.0
android.sdk_buildtools_source = cmdline-tools
android.accept_sdk_license = True
p4a.branch = release-2024.01.21
android.permissions = READ_EXTERNAL_STORAGE, WRITE_EXTERNAL_STORAGE, MANAGE_EXTERNAL_STORAGE, READ_MEDIA_IMAGES, READ_MEDIA_VIDEO, WAKE_LOCK

