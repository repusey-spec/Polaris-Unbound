from pathlib import Path
import sys, xml.etree.ElementTree as ET
r=Path(sys.argv[1]);app=r/'app'; h=app/'src/main/java/com/dd3boh/outertune'; d=app/'src/main/java/app/polaris/dualaccount'
def read(p):return p.read_text()
assert 'versionCode = 100805' in read(app/'build.gradle.kts')
assert 'applicationId = "app.polaris.music"' in read(app/'build.gradle.kts')
assert 'resourceConfigurations += listOf("en", "ko")' in read(app/'build.gradle.kts')
assert 'Icons.Rounded.Casino' not in read(h/'ui/screens/HomeScreen.kt')
assert 'PolarisSetup802(navController)' in read(h/'ui/navigation/AppNavGraph.kt')
assert not (h/'viewmodels/BackupRestoreViewModel.kt').exists()
assert 'val enableDynamicTheme = false' in read(h/'MainActivity.kt')
assert 'AccountOptions802.enabled(ctx,slot)' in read(d/'AccountStore.kt')
assert 'dualSlots800.forEach' in read(h/'ui/player/Player.kt')
assert 'AccountOptions802.slots(this)' in read(h/'playback/MusicService.kt')
assert '콘텐츠 조회' in read(d/'MainActivity.kt')
assert 'val polarisTabs = listOf(Home, Radio, Folders)' in read(h/'ui/screens/Screens.kt')
assert 'R.string.start_radio' not in read(h/'ui/menu/PlayerMenu.kt')
assert 'PolarisFtp.resolve' in read(h/'playback/MusicService.kt')
assert 'commons-net:commons-net' in read(app/'build.gradle.kts')
assert 'FtpScreen(' in read(h/'ui/navigation/AppNavGraph.kt')
for p in (app/'src/main/res').glob('*/polaris*.xml'): ET.parse(p)
assert 'AccountControl803()' in read(h/'ui/screens/settings/AccountSyncSettings.kt')
assert 'readForBrowse' in read(h/'ui/screens/HomeScreen.kt')
assert 'readForBrowse' in read(d/'DualCarCatalog.kt')
assert 'verify error stage=' in read(d/'LoginActivity.kt')
assert 'ComponentActivity' in read(d/'LoginActivity.kt')
assert '계정 '+ '1' not in read(d/'AccountOptions802.kt') # default derived from stable slot
for p in (app/'src/main/res').glob('values*/strings*.xml'):
 ET.parse(p)
for f in ['PolarisRadioNetwork.kt','PolarisRadioStreams.kt','PolarisVoiceRouter.kt','PolarisVpnActivity.kt']:
 assert (h/'polaris'/f).exists(),f

manifest=ET.parse(app/'src/main/AndroidManifest.xml').find('application')
attr='{http://schemas.android.com/apk/res/android}'
assert manifest.get(attr+'label')=='@string/app_name'
assert next(x for x in manifest.findall('activity') if x.get(attr+'name')=='.MainActivity').get(attr+'label')=='@string/app_name'
assert ET.parse(app/'src/main/res/values/app_name.xml').find("string[@name='app_name']").text=='Polaris 8.05'
assert 'versionName = "8.05"' in read(app/'build.gradle.kts')
assert 'Locale.KOREAN' not in read(h/'App.kt')+read(h/'MainActivity.kt')
assert 'hl = dataStore[ContentLanguageKey]' in read(h/'App.kt')
assert 'gl = dataStore[ContentCountryKey]' in read(h/'App.kt')
assert 'webProgress' in read(d/'LoginActivity.kt')
print('8.05 preflight passed')
