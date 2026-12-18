#!/usr/bin/env python3
"""7.19 phase-one preparation: isolated shared core, locale/lyrics removal. NO APK."""
from pathlib import Path
import re,sys,shutil
root=Path(sys.argv[1])
h=root/'app/src/main/java/com/dd3boh/outertune'
def edit(p,a,b):
 s=p.read_text(); assert s.count(a)==1,(str(p),a[:100],s.count(a));p.write_text(s.replace(a,b,1))
def regex(p,pattern,repl,expected=1,flags=0):
 s=p.read_text();s,n=re.subn(pattern,repl,s,flags=flags);assert n==expected,(p,pattern,n);p.write_text(s)
def lines(p,predicate):
 s=p.read_text();p.write_text(''.join(x for x in s.splitlines(keepends=True) if not predicate(x)))
def remove(p):
 assert p.exists(),p
 if p.is_dir():shutil.rmtree(p)
 else:p.unlink()
assert 'versionCode = 100719' in (root/'app/build.gradle.kts').read_text()
# Only localized folders; preserve all non-language configuration resources.
locale_keep={'values','values-ko','values-night','values-night-v31','values-v31'}
res=root/'app/src/main/res'
removed_locales=[]
for d in sorted(res.glob('values*')):
 if d.is_dir() and d.name not in locale_keep:
  removed_locales.append(d.name);remove(d)
assert len(removed_locales)==48
# Resource filtering includes merged dependency locales; do not affect YouTube content locale.
edit(root/'app/build.gradle.kts','        applicationId = "app.hush.music.polarisradio.debug"','        applicationId = "app.hush.music.polarisradio.debug"\n        resourceConfigurations += listOf("en", "ko")')
# Keep the existing Hilt access contract outside the widget implementation.
p=h/'widget/WidgetStore.kt'
start='/** How a broadcast receiver, which Hilt does not inject into here, reaches the one database. */'
end='/** Every list once, the ones the widgets show first:'
s=p.read_text();a=s.index(start);b=s.index(end,a);block=s[a:b];p.write_text(s[:a]+s[b:])
(h/'di/LibraryEntryPoint.kt').write_text('''package com.dd3boh.outertune.di

import com.dd3boh.outertune.db.MusicDatabase
import com.dd3boh.outertune.playback.DownloadUtil
import dagger.hilt.EntryPoint
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent

'''+block.replace('interface WidgetEntryPoint','interface LibraryEntryPoint'))
for p in h.rglob('*.kt'):
 s=p.read_text()
 if 'WidgetEntryPoint' not in s:continue
 if 'import com.dd3boh.outertune.widget.WidgetEntryPoint' in s:
  s=s.replace('import com.dd3boh.outertune.widget.WidgetEntryPoint','import com.dd3boh.outertune.di.LibraryEntryPoint')
 elif s.startswith('package com.dd3boh.outertune.widget') or 'package com.dd3boh.outertune.widget\n' in s:
  s=s.replace('package com.dd3boh.outertune.widget\n','package com.dd3boh.outertune.widget\n\nimport com.dd3boh.outertune.di.LibraryEntryPoint\n',1)
 else:raise AssertionError(p)
 p.write_text(s.replace('WidgetEntryPoint','LibraryEntryPoint'))
# Persist ordered IDs independently of Glance. Preserve the legacy 12-item limit and old stored rows.
(h/'playback/QuickPicksSnapshot720.kt').write_text('''package com.dd3boh.outertune.playback

import android.content.Context
import android.util.AtomicFile
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File

internal object QuickPicksSnapshot720 {
    private const val LIMIT = 12
    private val lock = Any()
    internal fun legacyIds(text: String?): List<String> {
        val lines = text?.trim()?.lines().orEmpty()
        if (lines.firstOrNull()?.trim() != "1") return emptyList()
        return lines.drop(1).mapNotNull { row ->
            val parts = row.split('\u0009')
            parts.getOrNull(1)?.takeIf { parts.firstOrNull() == "pick" && it.isNotEmpty() }
        }.take(LIMIT)
    }
    private fun file(context: Context) = AtomicFile(File(context.filesDir, "polaris_quick_picks_720.txt"))
    suspend fun read(context: Context): List<String> = withContext(Dispatchers.IO) {
        synchronized(lock) {
            try {
                file(context).readFully().toString(Charsets.UTF_8).lines().filter { it.isNotBlank() }.take(LIMIT)
            } catch (_: java.io.FileNotFoundException) {
                runCatching { legacyIds(File(context.filesDir, "widget/snapshot.tsv").readText()) }.getOrDefault(emptyList())
            } catch (_: Exception) { emptyList() }
        }
    }
    suspend fun save(context: Context, ids: List<String>) = withContext(Dispatchers.IO) {
        synchronized(lock) {
            val bytes = ids.take(LIMIT).joinToString("\\n").toByteArray(Charsets.UTF_8)
            val target = file(context)
            if (runCatching { target.readFully().contentEquals(bytes) }.getOrDefault(false)) return@synchronized
            val stream = target.startWrite()
            try { stream.write(bytes); target.finishWrite(stream) }
            catch (e: Exception) { target.failWrite(stream); throw e }
        }
    }
}
'''.replace("row.split('\t')","row.split('\\t')"))
# Use exactly the IDs written by Home; while widget still present, retain its existing writes too.
p=h/'viewmodels/HomeViewModel.kt'
edit(p,'import com.dd3boh.outertune.widget.WidgetStore','import com.dd3boh.outertune.widget.WidgetStore\nimport com.dd3boh.outertune.playback.QuickPicksSnapshot720')
edit(p,'            runCatching { WidgetStore.setList(context, which, songs) }','            if (which == WidgetList.QUICK_PICKS) runCatching { QuickPicksSnapshot720.save(context, songs.map { it.id }) }\n                .onFailure { Log.w("HomeViewModel", "Could not save AA quick picks", it) }\n            runCatching { WidgetStore.setList(context, which, songs) }')
p=h/'playback/MediaLibrarySessionCallback.kt'
edit(p,'            val shown = runCatching { WidgetStore.read(context).list(WidgetList.QUICK_PICKS).map { it.id } }.getOrDefault(emptyList())','            val shown = QuickPicksSnapshot720.read(context)')
for imp in ['import com.dd3boh.outertune.widget.WidgetList\n','import com.dd3boh.outertune.widget.WidgetStore\n']:
 edit(p,imp,'')
# Pull the playback document's application into an independent core helper without changing the
# existing requests, cache keys, opt-in, or fallback. No new remote fetch in this preparation step.
(h/'utils/PlaybackRouteDocument720.kt').write_text('''package com.dd3boh.outertune.utils

import android.content.Context
import com.dd3boh.outertune.BuildConfig
import com.dd3boh.outertune.constants.CachedPollsJsonKey
import com.dd3boh.outertune.constants.LastPollFetchKey

internal object PlaybackRouteDocument720 {
    fun restore(context: Context) = apply(context, context.dataStore[CachedPollsJsonKey])
    fun apply(context: Context, json: String?) {
        RemoteRoutes.read(json, BuildConfig.VERSION_CODE, context.dataStore[LastPollFetchKey] ?: 0L)
    }
}
''')
p=h/'App.kt'
edit(p,'import com.zionhuang.kugou.KuGou\n','')
edit(p,'        if (languageTag == "zh-TW") {\n            KuGou.useTraditionalChinese = true\n        }','')
edit(p,'        RemoteRoutes.read(dataStore[CachedPollsJsonKey], BuildConfig.VERSION_CODE, dataStore[LastPollFetchKey] ?: 0L)','        com.dd3boh.outertune.utils.PlaybackRouteDocument720.restore(this)')
p=h/'utils/PollChecker.kt'
edit(p,'        RemoteRoutes.read(json, BuildConfig.VERSION_CODE, store.get(LastPollFetchKey, 0L))','        PlaybackRouteDocument720.apply(context, json)')
# External lyrics removal: two original YouTube providers and all common/local processing untouched.
p=h/'lyrics/LyricsHelper.kt'
for a in ['        LyricsSources.BETTER_LYRICS to BetterLyricsProvider,\n','        LyricsSources.LRCLIB to LrcLibLyricsProvider,\n','        LyricsSources.KUGOU to KuGouLyricsProvider,\n']:edit(p,a,'')
p=h/'lyrics/LyricsSources.kt'
edit(p,'val DEFAULT = listOf(BETTER_LYRICS, YOUTUBE_CAPTIONS, LRCLIB, KUGOU, YOUTUBE_MUSIC)','val DEFAULT = listOf(YOUTUBE_CAPTIONS, YOUTUBE_MUSIC)')
# Keep old identifiers as persisted-setting compatibility, not selectable sources.
p=h/'lyrics/LyricsMatch.kt'
edit(p,'import com.dd3boh.lrclib.models.Track\n','')
s=p.read_text();a=s.index('    /**\n     * LRCLIB\'s best answer');b=s.index('    /** Whether lyrics carry timings',a);p.write_text(s[:a]+s[b:])
for name in ['BetterLyricsProvider.kt','LrcLibLyricsProvider.kt','KuGouLyricsProvider.kt']:remove(h/'lyrics'/name)
p=h/'ui/screens/settings/fragments/LyricsSourcesFrag.kt'
s=p.read_text();a=s.index('    val (betterLyrics,');b=s.index('    val (youTubeMusic,',a);s=s[:a]+s[b:]
a=s.index('    val on = mapOf(');b=s.index('    var open by rememberSaveable',a)
s=s[:a]+'''    val on = mapOf(LyricsSources.YOUTUBE_CAPTIONS to captions, LyricsSources.YOUTUBE_MUSIC to youTubeMusic)
    val switch = mapOf(LyricsSources.YOUTUBE_CAPTIONS to onCaptions, LyricsSources.YOUTUBE_MUSIC to onYouTubeMusic)
    val names = mapOf(
        LyricsSources.YOUTUBE_CAPTIONS to stringResource(R.string.lyrics_source_youtube_captions),
        LyricsSources.YOUTUBE_MUSIC to stringResource(R.string.lyrics_source_youtube_music),
    )
    val lines = mapOf(
        LyricsSources.YOUTUBE_CAPTIONS to stringResource(R.string.lyrics_source_youtube_captions_line),
        LyricsSources.YOUTUBE_MUSIC to stringResource(R.string.lyrics_source_youtube_music_line),
    )

'''+s[b:];p.write_text(s)
p=h/'ui/screens/settings/fragments/LyricFrag.kt'
s=p.read_text();a=s.index('    val (enableKugou,',s.index('fun ColumnScope.LyricSourceFrag()'));b=s.index('    val (preferLocalLyric',a);s=s[:a]+s[b:]
a=s.index('    if (Unreleased.LYRICS_SOURCES) {',s.index('fun ColumnScope.LyricSourceFrag()'));b=s.index('    // prioritize local lyric',a);p.write_text(s[:a]+'    LyricsSourcesEntry(sourcesRow)\n'+s[b:])
p=h/'ui/screens/settings/SettingsIndex.kt'
edit(p,'SettingEntry(Tour.ROUTE_LYRICS, R.string.lyrics_sources, words = listOf(R.string.search_words_lyrics_sources), there = Unreleased.LYRICS_SOURCES),','SettingEntry(Tour.ROUTE_LYRICS, R.string.lyrics_sources, words = listOf(R.string.search_words_lyrics_sources)),')
lines(p,lambda l:'SettingEntry(Tour.ROUTE_LYRICS, R.string.enable_lrclib,' in l or 'SettingEntry(Tour.ROUTE_LYRICS, R.string.enable_kugou,' in l)
p=h/'utils/ReportSettings.kt'
lines(p,lambda l:any(x in l for x in ['private val kuGou =','private val lrcLib =','private val betterLyrics =']))
edit(p,'listOf(kuGou, lrcLib, betterLyrics, youTubeLyrics, youTubeCaptions, localFirst, trim, sourceOrder)','listOf(youTubeLyrics, youTubeCaptions, localFirst, trim, sourceOrder)')
for module in ['kugou','lrclib']:
 edit(root/'settings.gradle.kts',f'include(":{module}")\n','')
 edit(root/'app/build.gradle.kts',f'    implementation(project(":{module}"))\n','')
 remove(root/module)
# Tests: remove provider-specific tests, preserve common and YouTube regression tests.
test=root/'app/src/test/java/com/dd3boh/outertune/lyrics'
for name in ['KuGouLyricsProviderTest.kt','LrcLibLyricsProviderTest.kt','LyricsProbe.kt']:remove(test/name)
# Remove obsolete BetterLyrics HTTP-provider tests only; preserve common TTML parser test.
p=test/'BetterLyricsTest.kt'
s=p.read_text();a=s.index('    @Test\n');b=s.index('    @Test\n    fun `TTML counts',a);p.write_text(s[:a]+s[b:])
p=test/'LyricsMatchTest.kt'
s=p.read_text().replace('import com.dd3boh.lrclib.models.Track\n','')
a=s.index('    private fun track(');b=s.index('    @Test',a);s=s[:a]+s[b:]
# remove only LrcLib-specific test sections; keep shared title/script/artist/ranking and timing tests
a=s.index('        val tracks = listOf(track',s.index('fun `a song with no artist'));b=s.index('\n    }',a);s=s[:a]+s[b:]
a=s.index('    @Test\n    fun `synced lyrics come');b=s.index('    @Test\n    fun `ranking keeps',a);s=s[:a]+s[b:];p.write_text(s)
p=test/'LyricsLookupTest.kt'
s=p.read_text();a=s.index('    /**\n     * KuGou skipping');b=s.index('    @Test',s.index('    @Test',a)+9);p.write_text(s[:a]+s[b:])
p=test/'LyricsSearchAllTest.kt'
s=p.read_text();a=s.index('    @Test\n    fun `LRCLIB and KuGou');b=s.find('    @Test',a+10)
if b==-1:b=s.rindex('}')
p.write_text(s[:a]+s[b:])
p=test/'LyricsSourcesTest.kt'
s=p.read_text();a=s.index('    @Test');b=s.index('    @Test\n    fun `the lookup',a)
p.write_text(s[:a]+'''    @Test fun oldSettingsAreMigratedWithoutDroppingYouTube() {
        val both = listOf("youtube_captions", "youtube_music")
        assertEquals(both, LyricsSources.order(null))
        assertEquals(both, LyricsSources.order(""))
        assertEquals(both, LyricsSources.order("better_lyrics,lrclib,kugou"))
        assertEquals(listOf("youtube_music", "youtube_captions"), LyricsSources.order("youtube_music,lrclib,youtube_captions,youtube_music"))
        assertEquals(both, LyricsSources.order("unknown,youtube_captions"))
    }

'''+s[b:])
# Regression for migration from the widget snapshot: the same ordering, bounded to 12.
(root/'app/src/test/java/com/dd3boh/outertune/playback/QuickPicksSnapshot720Test.kt').write_text('''package com.dd3boh.outertune.playback

import org.junit.Test
import org.junit.Assert.assertEquals

class QuickPicksSnapshot720Test {
    @Test fun oldSnapshotKeepsTheSameOrderedIds() {
        assertEquals(listOf("a", "b"), QuickPicksSnapshot720.legacyIds("1\\nat\\t1\\t0\\npick\\ta\\tA\\npick\\tb\\tB\\nrecent\\tc\\tC"))
        assertEquals(emptyList<String>(), QuickPicksSnapshot720.legacyIds(null))
        assertEquals(emptyList<String>(), QuickPicksSnapshot720.legacyIds("2\\npick\\ta"))
        assertEquals((0..11).map(Int::toString), QuickPicksSnapshot720.legacyIds("1\\n" + (0..20).joinToString("\\n") { "pick\\t$it\\tTitle" }))
    }
}
''')
# Static integrity checks with no false claim of a Kotlin/Android compile.
assert not (h/'lyrics/BetterLyricsProvider.kt').exists()
assert set(d.name for d in res.glob('values*'))==locale_keep
for path in h.rglob('*.kt'):
 s=path.read_text()
 assert not re.search(r'^import .*\.(?:kugou|lrclib)\.',s,re.M),path
 assert 'WidgetEntryPoint' not in s,path
assert 'AaForeground719.visibility(true)' in (h/'MainActivity.kt').read_text()
assert 'RemoteRoutes.applyNow' in (h/'utils/YTPlayerUtils.kt').read_text()
print('PASS: 48 locale folders, two external lyrics modules/three providers removed; shared core prepared, old YouTube routes/auth unchanged; actual compile required.')
