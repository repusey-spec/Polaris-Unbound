from pathlib import Path
import sys, xml.etree.ElementTree as ET
r=Path(sys.argv[1]);app=r/'app'; h=app/'src/main/java/com/dd3boh/outertune'; d=app/'src/main/java/app/polaris/dualaccount'
def read(p):return p.read_text()
assert 'versionCode = 100806' in read(app/'build.gradle.kts')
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
assert ET.parse(app/'src/main/res/values/app_name.xml').find("string[@name='app_name']").text=='Polaris 8.06'
assert 'versionName = "8.06"' in read(app/'build.gradle.kts')
assert 'Locale.KOREAN' not in read(h/'App.kt')+read(h/'MainActivity.kt')
assert 'hl = dataStore[ContentLanguageKey]' in read(h/'App.kt')
assert 'gl = dataStore[ContentCountryKey]' in read(h/'App.kt')
assert 'webProgress' in read(d/'LoginActivity.kt')
print('8.06 preflight passed')
# 8.06 regression guards: no release unless the actual last reported UI omissions are removed.
radio=read(h/'polaris/PolarisRadioFullPlayer.kt')
for forbidden in ['.verticalScroll(', 'StationArt.bitmap', 'Polaris Radio"', 'LIVE RADIO','programTime','실시간 라디오 · 채널 변경','TextButton']:
 assert forbidden not in radio,forbidden
assert '.basicMarquee(' in radio and 'maxLines = 1' in radio
assert 'Modifier.weight(1f).fillMaxWidth()' in radio
assert 'LazyColumn(state=listState,modifier=Modifier.fillMaxWidth().weight(1f)' in read(h/'polaris/PolarisRadioSettings801.kt')
main=read(h/'MainActivity.kt')
assert 'polarisPlayerSurface806(' in main and 'PlayerSurface806.MUSIC) BottomSheetPlayer' in main
assert 'radioMiniVisible) bottom += 72.dp' in main
assert 'PolarisLastSource.clear(service)' in read(h/'playback/PlayerConnection.kt')
assert 'player.currentMediaItem' in read(h/'polaris/PolarisShell.kt')
assert 'SettingsClickToReveal(stringResource(R.string.advanced))' not in read(h/'ui/screens/settings/LibrarySettings.kt')+read(h/'ui/screens/settings/fragments/DownloadsFrag.kt')
assert 'title = R.string.advanced' not in read(h/'ui/menu/PlayerMenu.kt')
assert 'settings/licenses' in read(h/'ui/screens/settings/SettingsScreen.kt')+read(h/'ui/navigation/AppNavGraph.kt')
assert 'settings/about")' not in read(h/'ui/screens/settings/SettingsScreen.kt')
assert 'DEFAULT_MP3_ROOT="/"' in read(h/'ftp/PolarisFtp.java')
assert '"/repusy/MP3"' not in read(h/'ftp/PolarisFtp.java')
assert 'ftp.setSocketFactory' in read(h/'ftp/PolarisFtp.java')
assert 'network.getAllByName(cfg.host)' in read(h/'ftp/PolarisFtp.java')
assert 'ftpNetwork(context)' in read(h/'ftp/PolarisFtp.java')
assert 'if (vpn && bindPhysical) network.bindSocket(s)' in read(h/'polaris/PolarisProtectedSocketFactory.kt')
assert '현재 폴더를 음악 경로로 지정' in read(h/'ftp/FtpScreen.kt')
assert 'adjustViewBounds = true' in read(h/'polaris/PolarisVpnActivity.kt')
assert 'maxHeight = dp801(140)' in read(h/'polaris/PolarisVpnActivity.kt')
assert 'AccountOptions802.setDual(ctx,enable);dual=enable' in read(d/'MainActivity.kt')
assert 'if(s!=AccountOptions802.primary(ctx)) PreferenceEntry(title={Text("트윈계정 로그인 / 변경")}' in read(d/'MainActivity.kt')
assert 'native(ctx) ?: read(ctx,slot)' in read(d/'AccountStore.kt')
assert 'AccountStore.readForBrowse(ctx,s)' in read(d/'DualLikes702.kt')
assert 'homeItem(key = "region_note")' not in read(h/'ui/screens/HomeScreen.kt')
assert 'val oobeStatus = OOBE_VERSION' in main
assert 'val WELCOME_BACK = false' in read(h/'constants/Unreleased.kt')
assert (app/'src/main/assets/polaris-upstream-license.txt').is_file()
assert (app/'src/main/assets/polaris-windscribe-notices.html').is_file()
assert '라디오 일반망 · 스트리밍 VPN' in read(h/'polaris/PolarisVpnActivity.kt')
assert '연결 분할 터널링' in read(h/'polaris/PolarisVpnActivity.kt')
assert 'keyRetryAt=System.currentTimeMillis()+15000' in read(h/'polaris/PolarisRadioLiveFeed801.java')
print('8.06 added source contracts passed')
