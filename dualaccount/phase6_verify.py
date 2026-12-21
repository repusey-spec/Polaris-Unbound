from pathlib import Path
import sys, xml.etree.ElementTree as ET
r=Path(sys.argv[1]);app=r/'app'; h=app/'src/main/java/com/dd3boh/outertune'; d=app/'src/main/java/app/polaris/dualaccount'
def read(p):return p.read_text()
assert 'versionCode = 100803' in read(app/'build.gradle.kts')
assert 'applicationId = "app.polaris.music"' in read(app/'build.gradle.kts')
assert 'resourceConfigurations += listOf("ko")' in read(app/'build.gradle.kts')
assert 'Icons.Rounded.Casino' not in read(h/'ui/screens/HomeScreen.kt')
assert 'PolarisSetup802(navController)' in read(h/'ui/navigation/AppNavGraph.kt')
assert not (h/'viewmodels/BackupRestoreViewModel.kt').exists()
assert 'val enableDynamicTheme = false' in read(h/'MainActivity.kt')
assert 'AccountOptions802.enabled(ctx,slot)' in read(d/'AccountStore.kt')
assert 'dualSlots800.forEach' in read(h/'ui/player/Player.kt')
assert 'AccountOptions802.slots(this)' in read(h/'playback/MusicService.kt')
assert '두 계정 동시 조회' in read(d/'MainActivity.kt')
for f in ['이전','재생/정지','다음','중지','로그인 / 변경','채널 선택 / 변경','로그인·조회 진단 복사','플레이리스트','혼합 추천곡','Polaris 본체 / VPN 설정']:
 assert f in read(d/'MainActivity.kt'),f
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
print("Polaris 8.03 static validation passed.")
