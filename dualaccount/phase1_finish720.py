#!/usr/bin/env python3
"""Polaris 7.20: disable retired features, remove providers, preserve data and playback."""
from pathlib import Path
import re,sys
r=Path(sys.argv[1]); h=r/'app/src/main/java/com/dd3boh/outertune'; res=r/'app/src/main/res'
def edit(p,a,b):
 s=p.read_text(); assert s.count(a)==1,(p,a[:90],s.count(a));p.write_text(s.replace(a,b))
def sub(p,pat,repl,n=None,flags=0):
 s=p.read_text();s,k=re.subn(pat,repl,s,flags=flags);assert n is None or k==n,(p,pat,k);p.write_text(s)
def drop_lines(p,cond):
 s=p.read_text();p.write_text(''.join(x for x in s.splitlines(keepends=True) if not cond(x)))
# Never display or fetch lyrics, regardless of saved settings and old database content.
p=h/'lyrics/LyricsHelper.kt'
p.write_text('''package com.dd3boh.outertune.lyrics
import com.dd3boh.outertune.db.MusicDatabase
import com.dd3boh.outertune.models.MediaMetadata
import org.akanework.gramophone.logic.utils.SemanticLyrics
import javax.inject.Inject
import javax.inject.Singleton

/** Compatibility boundary only: Polaris does not fetch or resolve lyrics. */
@Singleton
class LyricsHelper @Inject constructor(val database: MusicDatabase) {
    suspend fun getLyrics(mediaMetadata: MediaMetadata): SemanticLyrics? = null
    sealed interface Refetched {
        data class Found(val lyrics: SemanticLyrics) : Refetched
        data object NoneFound : Refetched
        data object Failed : Refetched
    }
    suspend fun refetch(mediaMetadata: MediaMetadata): Refetched = Refetched.NoneFound
    suspend fun getAllLyrics(mediaId: String, songTitle: String, songArtists: String,
        duration: Int, callback: (LyricsResult) -> Unit) = Unit
}
data class LyricsResult(val providerName: String, val lyrics: String, val rank: Int = 0)
''')
for name in ['YouTubeLyricsProvider.kt','YouTubeSubtitleLyricsProvider.kt','LocalLyricsProvider.kt']:
 (h/'lyrics'/name).unlink()
# Clear player/cast fetch path and hide all old lyrics pins including persisted ones.
p=h/'ui/player/PlayerPins.kt'
s=p.read_text().replace('PlayerPin.LYRICS, ','');p.write_text(s)
p=h/'ui/player/Player.kt'
edit(p,'    var showLyrics by rememberPreference(ShowLyricsKey, defaultValue = false)','    var showLyrics by remember { mutableStateOf(false) }')
p=h/'ui/player/Thumbnail.kt'
edit(p,'    var showLyrics by rememberPreference(ShowLyricsKey, defaultValue = false)','    var showLyrics by remember { mutableStateOf(false) }')
edit(p,'enabled = showLyricsOnClick,','enabled = false,')
# Remove the composable call that reaches lyrics sharing/video/image from the thumbnail.
sub(p,r'(?ms)^        AnimatedVisibility\(\n            visible = showLyrics && error == null,.*?^        }\n','',1)
p=h/'playback/CastSession.kt'
edit(p,'            lyricsJob = scope.launch { followLyrics(link) }','            lyricsJob = null')
# Hide settings and search entries; old DB schema stays for update compatibility.
p=h/'ui/screens/settings/SettingsIndex.kt'
drop_lines(p,lambda l: any('SettingEntry('+x in l for x in ['Tour.ROUTE_LYRICS','Tour.ROUTE_RECOGNITION','Tour.ROUTE_WIDGETS']))
p=h/'ui/screens/settings/SettingsTwoPane.kt'
drop_lines(p,lambda l:any(x in l for x in ['SettingsCategory(Tour.ROUTE_WIDGETS','SettingsCategory("settings/recognition"','SettingsCategory("settings/library/lyrics"']))
p=h/'ui/navigation/AppNavGraph.kt'
for route in ['"settings/recognition"','"recognition"','RecognitionShortcut.ROUTE','"recognition/history"','"settings/library/lyrics"']:
 sub(p,r'(?m)^        screen\('+re.escape(route)+r'\) \{\n[^\n]+\n        }',f'        screen({route}) {{\n            LaunchedEffect(Unit) {{ navController.popBackStack() }}\n        }}',1)
# Disable playlist recognition affordances (not assistant media search).
p=h/'ui/screens/playlist/LocalPlaylistScreen.kt'
sub(p,r'(?ms)^    if \(showRecognition && currentPlaylist != null\) \{.*?^    }\n','',1)
edit(p,'    var showRecognition by rememberSaveable { mutableStateOf(false) }\n','')
drop_lines(p,lambda l:'onIdentifySong = { showRecognition = true },' in l or 'onIdentifySong: () -> Unit,' in l)
sub(p,r'(?ms)^                            OutlinedButton\(\n                                onClick = \{ showRecognition = true },.*?^                            }\n','',1)
sub(p,r'(?ms)^                    IconButton\(onClick = onIdentifySong\) \{.*?^                    }\n','',1)
# Manifest removal is actual removal of app-widget and recognition entry points.
p=r/'app/src/main/AndroidManifest.xml'
sub(p,r'(?ms)^        <(activity|service|receiver)\s+android:name="\.(?:widget|recognition)\.[^"]+"(?:(?!>).)*?(?:/>|>.*?^        </\1>)\n','',8)
drop_lines(p,lambda l:any('android.permission.'+x+'"' in l for x in ['RECORD_AUDIO','FOREGROUND_SERVICE_MICROPHONE','FOREGROUND_SERVICE_MEDIA_PROJECTION']))
# Stop widget writes. AA snapshot remains an independent persistence path.
p=h/'viewmodels/HomeViewModel.kt'
sub(p,r'(?ms)^    private fun fillWidget\(which: WidgetList, songs: List<MediaMetadata>\) \{.*?^    }', '''    private fun saveQuickPicks(songs: List<MediaMetadata>) {
        if (songs.isEmpty()) return
        viewModelScope.launch(Dispatchers.IO) {
            runCatching { QuickPicksSnapshot720.save(context, songs.map { it.id }) }
                .onFailure { Log.w("HomeViewModel", "Could not save AA quick picks", it) }
        }
    }''',1)
drop_lines(p,lambda l:'fillWidget(WidgetList.FORGOTTEN_FAVOURITES' in l or 'fillWidget(WidgetList.KEEP_LISTENING' in l or 'import com.dd3boh.outertune.widget.' in l)
edit(p,'fillWidget(WidgetList.QUICK_PICKS, songs)','saveQuickPicks(songs)')
p=h/'playback/MusicService.kt'
sub(p,r'(?ms)^    private fun updateWidget\(stopped: Boolean = false\) \{.*?^    }\n','',1)
drop_lines(p,lambda l:'WidgetStore.followLikes(' in l or re.fullmatch(r'\s*updateWidget\(.*\)\s*',l) is not None or 'import com.dd3boh.outertune.widget.' in l)
# No deprecated worker rescheduling; cancel only specific jobs, preserve Exo download.
# Keep playback route document fetch under existing opt-in but do not present questions or transmit usage.
p=h/'MainActivity.kt'
edit(p,'                BackgroundCheckWorker.schedule(this@MainActivity)','''                listOf("recognise_later", "background_checks", "auto_backup", "auto_backup_now").forEach {
                    androidx.work.WorkManager.getInstance(this@MainActivity).cancelUniqueWork(it)
                }''')
edit(p,'                AutoBackup.schedule(this@MainActivity)','')
sub(p,r'(?m)^\s*coroutineScope.launch \{ activeCount.ping\(\) }\n','',2)
# Actual route parsing/fetch remains unchanged; no presentation.
p=h/'utils/PollChecker.kt'
a=p.read_text();start=a.index('        val answered =',a.index('private suspend fun pick(json'));end=a.index('\n    }',start)
p.write_text(a[:start]+'''        _current.value = null
        _currentAnnouncement.value = null
        return null'''+a[end:])
# BASS: explicitly display active solid and inactive dim-outline; label includes ON/OFF.
# Preserve the existing DSP enum and setting; change icon art/identity so AA does not reuse cache.
p=h/'playback/MusicService.kt'
edit(p,'R.drawable.polaris718_bass_off','R.drawable.polaris720_bass_off')
edit(p,'R.drawable.polaris718_bass_on','R.drawable.polaris720_bass_on')
s=p.read_text().replace('polaris714_stream_label','polaris720_stream_label');p.write_text(s)
# AA icon art uses the existing index two-note outline, not the prior single-note glyph.
d=res/'drawable'
on=(d/'polaris718_bass_on.xml').read_text();off=(d/'polaris718_bass_off.xml').read_text()
# OFF icon has a distinct slash; ON remains highlighted and unstruck.
off=off.replace('</vector>','<path android:strokeColor="#FFFFFFFF" android:strokeWidth="1.55" android:strokeLineCap="round" android:pathData="M4,20 L20,4"/></vector>')
(d/'polaris720_bass_off.xml').write_text(off)
(d/'polaris720_bass_on.xml').write_text(on)
note=re.search(r'<path .*?/>',(d/'polaris614_nav_streaming.xml').read_text()).group(0)
glyphs={'S':'M2,0 H0 V2 H2 V4 H0','T':'M0,0 H2 M1,0 V4','R':'M0,4 V0 H2 V2 H0 M1,2 L2,4','E':'M2,0 H0 V4 H2 M0,2 H2','A':'M0,4 V0 H2 V4 M0,2 H2','M':'M0,4 V0 L1,2 L2,0 V4','I':'M0,0 H2 M1,0 V4 M0,4 H2','N':'M0,4 V0 L2,4 V0','G':'M2,0 H0 V4 H2 V2 H1'}
paths=''.join(f'<group android:translateX="{1.2+i*2.4}"><path android:fillColor="#00000000" android:strokeColor="#FFFFFFFF" android:strokeWidth="0.55" android:strokeLineCap="round" android:strokeLineJoin="round" android:pathData="{glyphs[c]}"/></group>' for i,c in enumerate('STREAMING'))
(d/'polaris720_stream_label.xml').write_text('<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="24dp" android:height="24dp" android:viewportWidth="24" android:viewportHeight="24"><group android:scaleX="0.74" android:scaleY="0.74" android:translateX="3.1" android:translateY="-0.8">'+note+'</group><group android:translateY="18.5">'+paths+'</group></vector>')
# Version and displayed label.
p=r/'app/build.gradle.kts'
edit(p,'versionCode = 100719','versionCode = 100720')
edit(p,'versionName = "7.19"','versionName = "7.20"')
for p in [res/'values/strings.xml',res/'values-ko/strings.xml']:
 s=p.read_text();p.write_text(s.replace('Polaris 7.19','Polaris 7.20'))
print('Polaris 7.20 finishing patch applied')
p=h/'ui/player/Thumbnail.kt'
edit(p,'remember { mutableStateOf(false) }','remember { androidx.compose.runtime.mutableStateOf(false) }')
p=h/'playback/MusicService.kt'
edit(p,'.setDisplayName("스트리밍")','.setDisplayName("STREAMING")')
for p in [r/'app/src/main/AndroidManifest.xml',res/'values/app_name.xml']:
 s=p.read_text();assert 'Polaris 7.19' in s;p.write_text(s.replace('Polaris 7.19','Polaris 7.20'))
p=h/'ui/screens/settings/SettingsScreen.kt'
for route in ['settings/recognition','settings/library/lyrics']:
 sub(p,r'(?m)^            PreferenceEntry\(\n(?:(?!^            \)).*\n)*?                onClick = \{ navController.navigate\("'+route+r'"\) }\n            \)\n','',1)
p=h/'ui/screens/settings/fragments/BackupRestoreFrag.kt'
s=p.read_text();a=s.index('    // Automatic backups.');b=s.index('    // Read above the cards',a);s=s[:a]+s[b:];a=s.index('    ElevatedCard(',s.index('InfoLabel(stringResource(R.string.restore_lm_tooltip))'));b=s.index('    ElevatedCard(',a+1);s=s[:a]+s[b:];p.write_text(s)
p=h/'ui/screens/settings/SettingsIndex.kt'
drop_lines(p,lambda l:'SettingEntry(Tour.ROUTE_BACKUP, R.string.auto_backup' in l)
p=h/'ui/screens/walkthrough/Walkthrough.kt'
edit(p,'val here = NEW_THINGS.filter { it.there(install) }','val here = NEW_THINGS.filter { it.there(install) && it.action != NewThingAction.ADD_WIDGET && it.action != NewThingAction.ADD_TILE && it.id !in setOf("recognise", "recognition_tile", "widget", "widget_styles") }')
edit(p,'val shipped = TOUR_STOPS.filter { it.sinceVersionCode <= buildVersionCode }','val shipped = TOUR_STOPS.filter { it.sinceVersionCode <= buildVersionCode && it.id != "recognise" }')
drop_lines(p,lambda l:'closer("auto_backup",' in l)
# Cancel retired workers on process start as well (AA can start without the Activity).
p=h/'App.kt'
edit(p,'        super.onCreate()','''        super.onCreate()
        runCatching {
            val retired = androidx.work.WorkManager.getInstance(this)
            listOf("recognise_later", "background_checks", "auto_backup", "auto_backup_now").forEach {
                retired.cancelUniqueWork(it)
            }
        }''')
# Retain source compatibility for old settings/routes but do not launch update-check or usage requests.
p=h/'MainActivity.kt'
edit(p,'                coroutineScope.launch { updateChecker.check() }','')
print('Final UI and migration changes applied')
for name in ["AutoPlaylistScreen.kt","OnlinePlaylistScreen.kt"]:
 p=h/'ui/screens/playlist'/name
 sub(p,r'(?ms)^                    IconButton\(onClick = \{ navController.navigate\("recognition"\) }\) \{.*?^                    }\n','',1)
p=h/'ui/screens/search/SearchScreen.kt'
sub(p,r'(?ms)^                        Box\(\n(?:(?!^                        Box\().)*?\.tourTarget\(Tour.RECOGNISE\).*?^                        }\n','',1)
p=h/'ui/screens/settings/SettingsTwoPane.kt'
for target,func in [('Tour.ROUTE_WIDGETS','WidgetsSettings'),('"settings/recognition"','RecognitionSettings'),('"settings/library/lyrics"','LyricsSettings')]:
 edit(p,f'        {target} -> {func}(navController, scrollBehavior)',f'        {target} -> Unit')
p=h/'ui/navigation/AppNavGraph.kt'
edit(p,'                WidgetsSettings(navController, scrollBehavior)','                LaunchedEffect(Unit) { navController.popBackStack() }')
# No lyrics provider or retired pin is reachable via saved profile.
test=r/'app/src/test/java/com/dd3boh/outertune/playback/PolarisRetirement720Test.kt'
test.write_text('''package com.dd3boh.outertune.playback
import com.dd3boh.outertune.ui.player.PlayerPin
import com.dd3boh.outertune.ui.player.PlayerPins
import org.junit.Assert.assertFalse
import org.junit.Test
class PolarisRetirement720Test {
    @Test fun lyricPinsCannotReturnFromOldSettings() {
        assertFalse(PlayerPins.read("").values.flatten().contains(PlayerPin.LYRICS))
        assertFalse(PlayerPins.read("CLASSIC=LYRICS+LIKE;CONNECTED_TITLE=LYRICS;CONNECTED_ROW=LYRICS+TIMER")
            .values.flatten().contains(PlayerPin.LYRICS))
    }
}
''')
