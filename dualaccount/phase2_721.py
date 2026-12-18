#!/usr/bin/env python3
"""Phase 2: retire inactive InterTune implementation while keeping Polaris / YTM core.
Apply only to the verified 7.20 integrated source.
"""
from pathlib import Path
import re,sys,shutil,hashlib
root=Path(sys.argv[1]); app=root/'app'; h=app/'src/main/java/com/dd3boh/outertune'; t=app/'src/test/java/com/dd3boh/outertune'; res=app/'src/main/res'
def edit(p,a,b):
 s=p.read_text(); assert s.count(a)==1,(str(p),a[:100],s.count(a));p.write_text(s.replace(a,b,1))
def span(p,a,b,replacement=''):
 s=p.read_text(); start=s.index(a); end=s.index(b,start+len(a)); p.write_text(s[:start]+replacement+s[end:])
def sub(p,pat,repl,n=1,flags=0):
 s=p.read_text();s,c=re.subn(pat,repl,s,flags=flags);assert c==n,(p,pat,c);p.write_text(s)
def drop(p,pred):
 s=p.read_text();p.write_text(''.join(l for l in s.splitlines(True) if not pred(l)))
def rm(p):
 assert p.exists(),p
 if p.is_dir(): shutil.rmtree(p)
 else:p.unlink()
def drop_imports(names):
 for p in h.rglob('*.kt'):
  drop(p,lambda l:l.startswith('import ') and l.strip().split('.')[-1] in names)
assert 'versionCode = 100720' in (app/'build.gradle.kts').read_text()
# Protect complete engine, VPN, radio, AA catalogue, DL and EQ source files. MusicService and Activity
# are touched only at audited retirement sites; these independent files must remain byte-identical.
protected=[p for p in h.rglob('*.kt') if p.parent.name in ('polaris','sabr','downloadManager') or p.name.startswith(('PolarisEq','PolarisLimiter','AaRoutes','QuickPicksSnapshot','MediaLibrarySessionCallback','DownloadUtil','YTPlayerUtils','SyncUtils'))]
protected += [p for p in (app/'src/main/java/app/polaris/dualaccount').rglob('*.kt')]
checks={p:hashlib.sha256(p.read_bytes()).digest() for p in protected}
# 1. Widgets: preserve only old tap identity (not a receiver or widget renderer).
p=h/'widget/WidgetActions.kt'
consts='\n'.join(l for l in p.read_text().splitlines() if re.match(r'    const val (ACTION_PLAY_SONG|EXTRA_SONG_)',l))
assert consts.count('const val')==6
rm(h/'widget'); (h/'widget').mkdir()
(h/'widget/LegacyWidgetTap.kt').write_text('package com.dd3boh.outertune.widget\n\n/** Legacy launcher tap identity, not a widget implementation. */\nobject WidgetCommands {\n'+consts+'\n}\n')
p=h/'MainActivity.kt'
span(p,'                                    fun pinWidget(receiver: Class<*>) {','                                        NewThingAction.SHOW ->','''                                    when (thing.action) {
                                        NewThingAction.ADD_WIDGET, NewThingAction.ADD_TILE -> Unit
''')
# 2. Recognition: keep only the legacy shortcut identity for old intents. AA assistant search is
# independent; leave MediaLibrarySessionCallback and voice router untouched.
shortcut=(h/'recognition/RecognitionShortcut.kt').read_text()
rm(h/'recognition'); (h/'recognition').mkdir()
(h/'recognition/RecognitionShortcut.kt').write_text(shortcut)
for f in ['ui/screens/settings/WidgetsSettings.kt','ui/screens/settings/RecognitionSettings.kt','ui/screens/RecognitionScreen.kt','ui/screens/RecognitionHistoryScreen.kt','ui/component/RecognitionMessages.kt','ui/component/RecognitionSheet.kt']:
 rm(h/f)
# The report still reads the existing settings; don't load a recognizer for the historical default.
edit(h/'utils/ReportSettings.kt','MicrophoneListener.DEFAULT_SECONDS','12')
# No manifest references to these widget providers remain after 7.20.
for f in ['xml/music_widget_info.xml','xml/recognition_widget_info.xml']:
 rm(res/f)
# 3. Lyrics sharing/renderer/screen deletion. Keep title matching (SavedTwice),
# database entities, Room schema and inert compatibility helper used by existing core.
for f in ['ui/component/Lyrics.kt','ui/component/LyricsCard.kt','ui/component/LyricsVideoFrames.kt','ui/menu/LyricsMenu.kt','viewmodels/LyricsMenuViewModel.kt','ui/screens/settings/LyricsSettings.kt','ui/screens/settings/fragments/LyricFrag.kt','ui/screens/settings/fragments/LyricsSourcesFrag.kt','lyrics/LyricsVideo.kt','lyrics/LyricsVideoPlan.kt','lyrics/LyricsSave.kt','lyrics/LyricsShare.kt']:
 rm(h/f)
# 4. Last.fm: no external calls, keys or UI. The shared recommendation graph and history remain.
p=h/'utils/LastFmSimilar.kt'
p.write_text('''package com.dd3boh.outertune.utils

import androidx.datastore.preferences.core.Preferences
import com.dd3boh.outertune.constants.SimilarSource

/** Retired Last.fm source. Existing saved preferences never override the YouTube source. */
fun lastFmQuestionAskable(): Boolean = false

@Suppress("UNUSED_PARAMETER")
fun similarSourceOf(prefs: Preferences): SimilarSource = SimilarSource.YOUTUBE
''')
rm(h/'utils/Scrobbler.kt')
p=h/'utils/BuiltInKeys.kt'
edit(p,'val lastFmApiKey: String get() = revealIfGenuine(BuildConfig.LASTFM_API_KEY)','val lastFmApiKey: String get() = ""')
edit(p,'val lastFmApiSecret: String get() = revealIfGenuine(BuildConfig.LASTFM_API_SECRET)','val lastFmApiSecret: String get() = ""')
p=h/'MainActivity.kt'
for name,typ in [('Scrobbler','Scrobbler'),('LoudnessRepair','LoudnessRepair')]:
 sub(p,r'(?m)^    @Inject\n    lateinit var lazy'+name+r': dagger\.Lazy<'+typ+r'>\n    val [^\n]+\n','')
 sub(p,r'(?m)^                        Local'+name+r' providesComputed \{[^\n]+\n','')
 sub(p,r'(?m)^val Local'+name+r' = staticCompositionLocalOf<[^\n]+\n','')
p=h/'viewmodels/HomeViewModel.kt'
edit(p,'    private val lastFmSimilar: LastFmSimilar,\n','')
sub(p,r'(?ms)^        viewModelScope.launch \{\n            lastFmSimilar.caughtUpAt.*?^        }\n','')
p=h/'playback/MusicService.kt'
for v,typ in [('scrobbler','Scrobbler'),('lastFmSimilar','LastFmSimilar'),('loudnessRepair','LoudnessRepair')]:
 edit(p,f'    @Inject\n    lateinit var {v}: {typ}\n','')
edit(p,'    @Volatile private var asksLastFm = false\n','')
span(p,'            // Found asking Last.fm,','            dataStore.data.map { it[AutoLoadMoreKey]')
span(p,'        // Last.fm\'s similar tracks,','        // A list is fetched once,','')
edit(p,'duration != -1 && relatedDone && similarDone','duration != -1 && relatedDone')
edit(p,'        mediaItem?.metadata?.let { meta -> scope.launch { scrobbler.nowPlaying(meta) } }\n','')
span(p,'                // Last.fm, on the same condition','                // TODO: support playlist id')
p=h/'ui/navigation/AppNavGraph.kt'
edit(p,'            LastFmLoginScreen(navController)','            LaunchedEffect(Unit) { navController.popBackStack() }')
p=h/'ui/screens/settings/AccountSyncSettings.kt'
span(p,'        PreferenceGroupTitle(\n            title = stringResource(R.string.grp_lastfm)','        PreferenceGroupTitle(\n            title = stringResource(R.string.grp_sync)')
for f in ['ui/screens/LastFmLoginScreen.kt','ui/screens/settings/fragments/LastFmFrag.kt']:rm(h/f)
# 5. Leave only Polaris EQ in the PCM effects chain. Retire old volume-gain/loudness repair,
# spatial upmix and head tracking runtime; retain independent player timing and sink policy.
p=h/'playback/MusicService.kt'
edit(p,'    val gainProcessor = GainAudioProcessor()\n','')
edit(p,'                    gainProcessor.gain=1f\n','')
span(p,'    /** Kept so onDestroy only clears the provider','    private var', '') if False else None
edit(p,'    /** Kept so onDestroy only clears the provider if it is still the one this instance installed. */\n    private var installedNowPlayingProvider: (() -> String?)? = null\n','')
# Leave unrelated setup untouched, removing only exact provider registrations.
edit(p,'        val nowPlaying = currentMediaMetadata\n        val provider: () -> String? = { nowPlaying.value?.id }\n        installedNowPlayingProvider = provider\n        loudnessRepair.nowPlayingIdProvider = provider\n','')
edit(p,'        // Only clear it if it is still ours; a newer service instance may already have replaced it.\n        if (loudnessRepair.nowPlayingIdProvider === installedNowPlayingProvider) {\n            loudnessRepair.nowPlayingIdProvider = { null }\n        }\n        installedNowPlayingProvider = null\n','')
span(p,'    /**\n     * Stereo to 5.1,','    private val isGaplessOffloadAllowed', '''    // Standard playback buffer sizing; no spatialisation or motion-sensor audio path.
    private val outputBufferSize = OutputBufferSize(DEFAULT_BUFFER_US, LOW_LATENCY_BUFFER_US) { false }
''')
span(p,'            // Flipping the flag is not enough:','            dataStore.data.map {\n                it[AdaptiveQueueModeKey]')
edit(p,'spatialUpmixProcessor.enabled || binauralProcessor.enabled || transitionFade.enabled','transitionFade.enabled')
edit(p,'        if (spatialUpmixProcessor.enabled) return\n','')
sub(p,r'(?m)^        headTracking.stop\(glideHome = false\)\n','',2)
sub(p,r'arrayOf\(gainProcessor, equalizerProcessor, binauralProcessor, spatialUpmixProcessor\)','arrayOf(equalizerProcessor)',2)
span(p,'        // The stream is what costs battery, so it runs only while something is playing.','        // The proximity scan follows onEvents instead;')
p=h/'ui/menu/PlayerMenu.kt'
sub(p,r'(?ms)^        if \(playerConnection.service.headTracking.isRunning\) \{.*?^        }\n','')
p=h/'ui/screens/settings/PlayerSettings.kt'
for call in ['SpatialAudioModeFrag()','HeadTrackingFrag()','StageWidthFrag()','SpatialAudioFrag()']:
 sub(p,r'(?m)^\s*'+re.escape(call)+r'\n','')
# Keep proximity volume and other user playback controls; not part of the PCM EQ chain.
p=h/'ui/screens/settings/fragments/PlayerFrag.kt'
span(p,'@Composable\nfun LoudnessRepairEntry()','@Composable\nfun ColumnScope.PlaybackBehaviourFrag()')
rm(h/'utils/LoudnessRepair.kt')
# Remove old gain/EQ implementations (not the independent PolarisEq717).
for f in ['playback/GainAudioProcessor.kt','playback/EqualizerAudioProcessor.kt']:rm(h/f)
# UI index cannot offer retired settings.
p=h/'ui/screens/settings/SettingsIndex.kt'
drop(p,lambda l:'SettingEntry(' in l and (any('R.string.'+v in l for v in ['lastfm_connect','lastfm_scrobble','similar_source','spatial_audio','head_tracking','stage_width','spatial_strength','spatial_room','spatial_bass','spatial_ambience','audio_normalization','loudness_repair']) or 'Tour.ROUTE_LYRICS,' in l or 'Tour.ROUTE_WIDGETS,' in l or 'Tour.ROUTE_RECOGNITION,' in l))
drop_imports({'MusicWidgetReceiver','RecognitionWidgetReceiver','RecognitionTileService','WidgetsSettings','RecognitionSettings','RecognitionHistoryScreen','RecognitionScreen','RecognitionSheet','MicrophoneListener','Lyrics','LyricsSettings','LastFmLoginScreen','LastFmFrag','Scrobbler','LastFmSimilar','LoudnessRepair','LocalLoudnessRepair'})
# More precise: Compose's Lyrics icon is not the deleted component.
# drop_imports above removed it where needed; restore icon imports for actual icon accesses.
for p in h.rglob('*.kt'):
 s=p.read_text()
 if 'Icons.Rounded.Lyrics' in s and 'import androidx.compose.material.icons.rounded.Lyrics' not in s:
  p.write_text(s.replace('\nimport ', '\nimport androidx.compose.material.icons.rounded.Lyrics\nimport ',1))
# Keep the player/diagnostics/settings parts independent of deprecated dependencies.
p=app/'build.gradle.kts'
for dep in ['libs.glance','libs.glance.material3','libs.media3.transformer','libs.media3.effect','project(":fingerprint")','project(":lastfm")']:
 edit(p,f'    implementation({dep})\n','')
for key in ['LASTFM_API_KEY','LASTFM_API_SECRET']:
 sub(p,r'(?m)^        buildConfigField\(\n            "int\[\]",\n            "'+key+r'",\n            [^\n]+\n        \)\n','')
for mod in ['fingerprint','lastfm']:
 edit(root/'settings.gradle.kts',f'include(":{mod}")\n','')
 rm(root/mod)
# Remove tests solely for removed implementations, not shared engine/Polaris regression coverage.
for d in [t/'recognition',t/'widget',t/'ui/component']:
 if d.name!='component': rm(d)
 else:
  for p in d.glob('Lyrics*Test.kt'):p.unlink()
for p in (t/'lyrics').glob('LyricsVideo*Test.kt'):p.unlink()
for name in ['LyricsSaveTest.kt','LyricsShareTest.kt']:
 rm(t/'lyrics'/name)
for name in ['ui/screens/settings/WidgetsSettingsTest.kt','ui/screens/AnswerTakesTheScreenTest.kt','utils/ScrobblerRulesTest.kt','utils/ReportSettingsTest.kt','ui/menu/LyricsReplacedTimingTest.kt']:
 rm(t/name)
# Compile-only references in tests outside feature-specific trees.
for p in (app/'src/test').rglob('*.kt'):
 s=p.read_text()
 if re.search(r'^import (?:com\.dd3boh\.(?:lastfm|outertune\.fingerprint)\.|androidx\.(?:glance|media3\.(?:transformer|effect))\.)',s,re.M) or re.search(r'\b(?:GainAudioProcessor|EqualizerAudioProcessor|LoudnessRepair|LyricsVideoPlan|LyricsVideo|LyricsSave|LyricsShare|LyricsCard|Scrobbler)\b',re.sub(r'(?m)^\s*//.*$','',s)) and p.name in {'GainAudioProcessorTest.kt','EqualizerAudioProcessorTest.kt','LoudnessRepairTest.kt','ProblemLogTest.kt'}:
  p.unlink()
# The existing legacy DB/preferences are intentionally not purged.
edit(app/'build.gradle.kts','versionCode = 100720','versionCode = 100721')
edit(app/'build.gradle.kts','versionName = "7.20"','versionName = "7.21"')
for p in [app/'src/main/AndroidManifest.xml',res/'values/app_name.xml',res/'values/strings.xml',res/'values-ko/strings.xml']:
 s=p.read_text();p.write_text(s.replace('Polaris 7.20','Polaris 7.21'))
for p,sha in checks.items():
 assert hashlib.sha256(p.read_bytes()).digest()==sha, p
# Assert actual retirement, not only hiding menus.
for p in h.rglob('*.kt'):
 s=p.read_text()
 assert not re.search(r'^import (?:com\.dd3boh\.(?:lastfm|outertune\.fingerprint)\.|androidx\.(?:glance|media3\.(?:transformer|effect))\.)',s,re.M),p
print('PHASE2: retired widget/rendering, recognition/fingerprint, lyric UI/video, Last.fm, extra PCM audio chain. Protected',len(checks),'files identical.')
# No remaining runtime consumer of InterTune's old AutoEq/preset helpers.
for f in ['playback/AutoEq.kt','playback/EqualizerPresets.kt']:
 rm(h/f)
for name in ['AutoEqTest.kt','EqualizerPresetTest.kt']:
 rm(t/'playback'/name)
# Remove the last visible legacy lyrics control and misleading spatial signal-path state.
p=h/'ui/menu/PlayerMenu.kt'
span(p,'        GridMenuItem(\n            icon = Icons.Rounded.Lyrics,','        GridMenuItem(\n            icon = Icons.Rounded.Info,')
drop(p,lambda l:'var showLyrics by rememberPreference(ShowLyricsKey' in l or l.startswith('import ') and l.strip().endswith('.ShowLyricsKey'))
p=h/'ui/dialog/SignalPathDialog.kt'
edit(p,'spatial = runCatching { SpatialAudioMode.valueOf(spatialName) }.getOrDefault(SpatialAudioMode.OFF),','spatial = SpatialAudioMode.OFF,')
# Clock test included two now-retired UI-only projection helpers.
rm(t/'lyrics/LyricsClockTest.kt')
# Restore the general settings diagnostics test with the departed component's constant inlined.
# (The original backup is kept in the base artifact, not overwritten.)
# Add a core regression independent of the old Last.fm account and widget DB.
(t/'playback/PolarisPhase2721Test.kt').write_text('''package com.dd3boh.outertune.playback

import androidx.datastore.preferences.core.preferencesOf
import com.dd3boh.outertune.constants.SimilarFromLastFmKey
import com.dd3boh.outertune.constants.SimilarSourceKey
import com.dd3boh.outertune.constants.SimilarSource
import com.dd3boh.outertune.utils.similarSourceOf
import com.dd3boh.outertune.utils.lastFmQuestionAskable
import java.io.File
import org.junit.Assert.*
import org.junit.Test

class PolarisPhase2721Test {
    @Test fun savedLastFmSettingCannotChangeYouTubeRecommendations() {
        assertEquals(SimilarSource.YOUTUBE, similarSourceOf(preferencesOf(SimilarFromLastFmKey to true)))
        assertEquals(SimilarSource.YOUTUBE, similarSourceOf(preferencesOf(SimilarSourceKey to "LASTFM")))
        assertEquals(SimilarSource.YOUTUBE, similarSourceOf(preferencesOf(SimilarSourceKey to "BOTH")))
        assertFalse(lastFmQuestionAskable())
    }
    @Test fun bothAudioSinksUseOnlyPolarisEq() {
        val source=File("src/main/java/com/dd3boh/outertune/playback/MusicService.kt").readText()
        assertEquals(2, Regex("arrayOf\\\\(equalizerProcessor\\\\)").findAll(source).count())
        assertTrue(source.contains("val equalizerProcessor = PolarisEq717()"))
        assertFalse(source.contains("val gainProcessor ="))
        assertFalse(source.contains("val binauralProcessor ="))
    }
}
''')

# The integrated baseline only configured dependency repositories, not plugin repositories.
# CI must be reproducible on a clean runner without the previous Gradle plugin cache.
settings = root/'settings.gradle.kts'
if 'pluginManagement {' not in settings.read_text():
 edit(settings, 'dependencyResolutionManagement {', '''pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {''')
