#!/usr/bin/env python3
"""Validate the 8.01 patch and prove the critical playback sources match 8.0."""
from pathlib import Path
import sys, hashlib, xml.etree.ElementTree as ET
root=Path(sys.argv[1])
protected={'app/src/main/java/com/dd3boh/outertune/polaris/PolarisRadioNetwork.kt': 'd2b9c840860626d1c6e91d072b06db4bd7e236421f65eb4cb559325f0aecb777', 'app/src/main/java/com/dd3boh/outertune/polaris/PolarisRadioStreams.kt': '0f91bf73ab58f50a677aa4d12b3d380685ee70bf186b26d1e5b6adfc3162417f', 'app/src/main/java/com/dd3boh/outertune/polaris/PolarisVoiceRouter.kt': '27147fd487d3a6beda1f8c050559aa077e8d3096471c60ccd0513c977b726e00', 'app/src/main/java/com/dd3boh/outertune/polaris/PolarisRadioPlaylist.kt': '9fe0ebc30d45ba8fa61da2ec64c95667f9f6009e6a1567ced229573fd2a041a2', 'app/src/main/java/com/dd3boh/outertune/polaris/RadioBass702.kt': '7fddf2ddbe41b83bc25cb367693e65059aaae9f7a35d10396e313dac5be7cc1b', 'app/src/main/java/com/dd3boh/outertune/polaris/PolarisRouteIpProbe.kt': 'b407e187c1a7c661ca31117b0cc55c25b1be916353a752fe4abe5392090e15ba', 'app/src/main/java/com/dd3boh/outertune/utils/YTPlayerUtils.kt': '36c593b066a40c1dbceec5e422b4a19afa71e50d78300cfdd57c36cffccc23df', 'app/src/main/java/com/dd3boh/outertune/playback/MusicService.kt': '34aa5b71c2165e67c79c1d473397ff369320a675bf29335b1b85c7f6cce00829', 'app/src/main/java/com/dd3boh/outertune/playback/AaRoutes705.kt': 'd3d7a7d4bb23fb1107b94053de9e437b29e588dd61dbcf327614ad79d2ae8db4', 'app/src/main/java/com/dd3boh/outertune/playback/PolarisEq717.kt': 'e852f48b91877389a7f26814682b2bfaa98b890a1e0b7dc7d40b0cea75b63de2', 'app/src/main/java/com/dd3boh/outertune/playback/MediaLibrarySessionCallback.kt': '0427cdebedc1c7006662bf3a9dcc3e3e4df18159902bae6bce227b2ee3c62536', 'app/src/main/java/com/dd3boh/outertune/playback/PolarisLimiter718.kt': '9a38f95f265535bc23fb7b6092249b96b06eb60ddc4115caf057ee7f0ab54653', 'app/src/main/java/com/dd3boh/outertune/playback/PlayerConnection.kt': '0c882b8145dab436f2184f1f44752c9eab15f5a36e435913aa0349ac651de8af', 'app/src/main/java/com/dd3boh/outertune/playback/QuickPicksSnapshot720.kt': '5bb3a23e1ab9c837cbe9a5feffbeb636be1113182ba0b836a7830371026dbd32', 'app/src/main/java/com/dd3boh/outertune/playback/DownloadUtil.kt': 'd4bb939a9ae1ab17f00f95538ab69146e82e6de10cb2d6d96a1a69b1e2b97a47', 'app/src/main/java/app/polaris/dualaccount/MainActivity.kt': '6b837e36220edcebf0ed77af3e8ed0e0f197824a125de142a3000ec4f665321c', 'app/src/main/java/app/polaris/dualaccount/Library.kt': 'c17df2f94deea9bc403242ea490d20a9797e622f6a6470bd617036c6e95e19ac', 'app/src/main/java/app/polaris/dualaccount/AccountStore.kt': '2b6b5a96e4dfcbd1dd9479ee3adacb480075bc07456601d2749f6a68e9876fc1', 'app/src/main/java/app/polaris/dualaccount/DualArt702.kt': '81a065161237f3035b96af52a147587172dfdf9925ffa2a579b824a3dc9115c6', 'app/src/main/java/app/polaris/dualaccount/EngineBridge.kt': 'dfa48866d22fe84f31b457ade6f427abb73ec911035e80fa272608d5f83595a6', 'app/src/main/java/app/polaris/dualaccount/LoginActivity.kt': '8a9f421c7f8d819e6aa18a24cfe829ade83dfbfb3aa52b7ed2fa0a997a5d01dc', 'app/src/main/java/app/polaris/dualaccount/LoginDiagnostics.kt': '4f84a51cfd934834240bce1a48e6ab8ffdd8e391c1ac1a56f75579337b7cce2e', 'app/src/main/java/app/polaris/dualaccount/DualCarCatalog.kt': '9e1babc10b82676c38179aed1d066eda775f96173fd9a51e98b1611be3543399', 'app/src/main/java/app/polaris/dualaccount/PolarisStreaming701.kt': 'c76eb696c2aae9dabf204ee013988909eaaf10cbe0a8589272d84732945b20e6', 'app/src/main/java/app/polaris/dualaccount/DualLikes702.kt': 'ac92e9973f4603e2b89a5e020d167c4ed491ee928a50e3726c04d9ab897525a4'}
for path, expected in protected.items():
    assert hashlib.sha256((root/path).read_bytes()).hexdigest()==expected, "Protected file changed: "+path
p=root/'app/src/main/java/com/dd3boh/outertune'
def read(path):return (p/path).read_text()
assert 'versionCode = 100801' in (root/'app/build.gradle.kts').read_text()
assert '자주듣는채널' not in read('polaris/PolarisRadioScreen.kt')
assert 'prefs.edit().putString("region",value).apply()' in read('polaris/PolarisRadioScreen.kt')
assert 'PolarisLiveRadioPanel801(stationId)' in read('polaris/PolarisRadioFullPlayer.kt')
live=read('polaris/PolarisRadioLiveFeed801.java')
assert live.count('PolarisRadioNetwork.openConnection') == 3 and '.openConnection()' not in live
assert 'jobs.shutdownNow()' in live
assert 'connection.softKillPlayer()' in read('polaris/PolarisShell.kt')
assert 'playerConnection.softKillPlayer(); state.dismiss()' in read('ui/player/Player.kt')
assert 'Icons.Rounded.Close' in read('ui/player/MiniPlayer.kt')
assert 'barOffset > (-44).dp' in read('polaris/PolarisShell.kt')
assert 'if (failed)' in read('polaris/PolarisShell.kt')
for name in ['LibraryScreen.kt','LibraryPlaylistsScreen.kt']:
    assert 'HideOnScrollFAB(' not in read('ui/screens/library/'+name)
assert 'showCreatePlaylistDialog = true' in read('ui/screens/library/LibraryPlaylistsScreen.kt')
for name in ['player_pins','queue_button','player_buttons_style','proximity_volume','equalizer_headphones','usage_count_enabled','polls_enabled']:
    assert 'R.string.'+name not in read('ui/screens/settings/SettingsIndex.kt')
assert 'putExtra(LoginRoute.CHANNEL_MODE,true)' in read('polaris/PolarisRadioSettings801.kt')
assert 'suspend fun ping() = Unit' in read('utils/ActiveCount.kt')
for locale in ('values','values-ko'):
    doc=ET.parse(root/'app/src/main/res'/locale/'strings.xml')
    names=[x.attrib['name'] for x in doc.getroot() if x.tag=='string']
    assert len(names)==len(set(names)), locale
print(f'8.01 static validation passed; {len(protected)} protected core files byte-identical.')
