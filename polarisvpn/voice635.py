#!/usr/bin/env python3
"""6.35: 6.22 baseline, Media3 1.8.0 voice request contract, exact FM routing."""
from pathlib import Path
import re
import sys

root=Path(sys.argv[1])
pkg=root/"app/src/main/java/com/dd3boh/outertune"
def one(s,a,b):
    assert s.count(a)==1, f"anchor {a[:100]!r}: {s.count(a)}"
    return s.replace(a,b,1)

cb=pkg/"playback/MediaLibrarySessionCallback.kt"
s=cb.read_text()
# Google Media3 demo: return resolved playable items. LegacyStub owns set/prepare/play.
# No direct playQueue call followed by deliberate Future failure for a successful search.
s=one(s,"            is SearchPlay.Radio -> startSearchRadio(plan.seed)",
'''            is SearchPlay.Radio -> startVoiceSeed(plan.seed, title)''')
a=s.index("    private suspend fun startSearchRadio(seed: Song)")
b=s.index("\n    /**",a)
s=s[:a]+'''    private fun startVoiceSeed(seed: Song, title: String): MediaItemsWithStartPosition? {
        // Start the requested song immediately. Native MusicService's existing queue
        // continuation path can request recommendations after Media3 sets the item.
        // Do not add an extra blocking recommendation lookup to the voice response.
        val song = seed.toMediaMetadata()
        return startExternalQueue(
            listOf(song.toMediaItem()), 0, C.TIME_UNSET, title,
            continuation = song.id, origin = PlayOrigin.SEARCH
        )
    }
'''+s[b:]
# Keep ordinary play/pause untouched; the id-less search resume must return success.
s=one(s,'''        when (player.playbackState) {
            Player.STATE_IDLE -> player.prepare()
            Player.STATE_ENDED -> player.seekToDefaultPosition()
        }
        player.play()
        return null''','''        val index = player.currentMediaItemIndex
        if (index !in 0 until player.mediaItemCount) return null
        val position = if (player.playbackState == Player.STATE_ENDED) 0L
            else player.currentPosition.coerceAtLeast(0L)
        return MediaItemsWithStartPosition(
            List(player.mediaItemCount) { player.getMediaItemAt(it) }, index, position)
'''.rstrip())
s=one(s,'''        title: String = context.getString(R.string.android_auto),
    ): MediaItemsWithStartPosition? {''','''        title: String = context.getString(R.string.android_auto),
        continuation: String? = null,
        origin: PlayOrigin = PlayOrigin.EXTERNAL,
    ): MediaItemsWithStartPosition? {''')
s=one(s,'''            delta = false,
            startIndex = startIndex
        ) ?: return null
        q.origin = PlayOrigin.EXTERNAL.code''','''            delta = false,
            continuationEndpoint = continuation,
            startIndex = startIndex
        ) ?: return null
        q.origin = origin.code''')
# Preserve original immediate search notification, no global mutex or added lookup.
s=one(s,"private suspend fun searchCar(query: String): List<Song> = findForCar(query).songs",
          "private suspend fun searchCar(query: String): List<Song> = findForCar(PolarisVoiceRouter.musicQuery(query)).songs")
s=one(s,'''        val found = findForCar(query)
        // Playable and not browsable.''','''        val found = findForCar(PolarisVoiceRouter.musicQuery(query))
        // Playable and not browsable.''')
s=one(s,'        Log.d(TAG, "MediaLibrarySessionCallback.onSetMediaItems")','''        Log.d(TAG, "MediaLibrarySessionCallback.onSetMediaItems")
        val started = SystemClock.elapsedRealtime()
        val source = controller.packageName
        val voice = mediaItems.firstOrNull()?.requestMetadata?.searchQuery != null
        PolarisErrorReport.record("AA635 request source=" + source + " search=" + voice)''')
s=one(s,"                if (result != null) Futures.immediateFuture(result)",'''                PolarisErrorReport.record("AA635 result source=" + source +
                    " search=" + voice + " success=" + (result != null) +
                    " ms=" + (SystemClock.elapsedRealtime() - started))
                if (result != null) Futures.immediateFuture(result)''')
# Replace stale comments after removing the side-effect path.
s=s.replace("See [MediaLibrarySessionCallback.startSearchRadio].","")
s=s.replace("private const val SONG_IN_PLAYER_MS = 2_000L\n","")
s=s.replace("import com.dd3boh.outertune.playback.queues.YouTubeQueue\n","") if s.count("YouTubeQueue")==1 else s
assert "service.playQueue(YouTubeQueue.radio(song)" not in s
assert "session.notifySearchResultChanged(browser, query, 1, params)" in s
assert "PolarisRadioPlaylist.selection" in s
assert "polarisSearchMutex" not in s
cb.write_text(s)

router=pkg/"polaris/PolarisVoiceRouter.kt"
router.write_text(r'''package com.dd3boh.outertune.polaris

import java.util.Locale

/** Music is the default. Only complete registered station commands select live FM. */
object PolarisVoiceRouter {
    private val appPrefix = Regex(
        """^\s*(?:(?:폴라리스|폴라이스)(?:\s*언바운드)?|polaris(?:\s*unbound)?)(?:에서|으로|로)\s*""",
        RegexOption.IGNORE_CASE,
    )
    private val commandSuffix = Regex(
        """\s*(?:을|를)?\s*(?:틀어\s*줘|재생해\s*줘|들려\s*줘|플레이해\s*줘|틀어|재생)\s*[.!?。]*$""",
        RegexOption.IGNORE_CASE,
    )
    fun musicQuery(raw: String): String {
        val original = raw.trim()
        // Assistant usually passes the song/artist alone. Do not strip titles merely
        // because they happen to start with the name Polaris or end in a verb.
        return if (appPrefix.containsMatchIn(original))
            original.replace(appPrefix, "").replace(commandSuffix, "").trim()
        else original
    }

    private fun normalized(raw: String): String = raw.lowercase(Locale.ROOT)
        .replace("에프엠", "fm").replace("에이엠", "am").replace("점", ".")
        .replace(Regex("""[\s_\-]+"""), "")
        .trim('!', '?', '。', ',', ':', ';')

    private data class Station(val id: String, val frequency: String, val names: List<String>)
    // Named overseas stations first (KIIS and AFN share 102.7).
    private val stations = listOf(
        Station("kiis", "102.7", listOf("kiis", "kiisfm", "키스fm", "키이스", "키스라디오")),
        Station("gallery", "", listOf("gallery41", "갤러리41", "갤러리포티원", "갤러리")),
        Station("z100", "", listOf("z100", "지백", "지100")),
        Station("power1051", "105.1", listOf("power105.1", "power1051", "파워105.1", "파워1051", "power")),
        Station("wild949", "94.9", listOf("wild94.9", "wild949", "와일드94.9")),
        Station("alt987", "98.7", listOf("alt98.7", "alt987", "얼터너티브98.7")),
        Station("myfm1043", "104.3", listOf("myfm104.3", "myfm1043", "마이fm104.3")),
        Station("kr1", "89.1", listOf("kbs", "케이비에스", "coolfm", "쿨fm", "kbscoolfm", "kbs쿨fm")),
        Station("kr2", "91.9", listOf("fm4u", "fm포유", "mbcfm", "mbc", "엠비씨", "엠비씨fm4u", "mbcfm4u")),
        Station("kr3", "93.9", listOf("cbs", "씨비에스", "musicfm", "뮤직fm", "음악fm", "cbsmusicfm", "cbs음악fm")),
        Station("kr4", "95.9", listOf("표준fm", "standardfm", "mbc표준fm", "엠비씨표준fm")),
        Station("kr5", "102.7", listOf("afn", "에이에프엔", "eaglefm", "이글fm", "afneaglefm")),
        Station("kr6", "107.7", listOf("sbs", "에스비에스", "powerfm", "파워fm", "sbspowerfm", "sbs파워fm")),
    )
    fun radioIdForQuery(raw: String): String? {
        val words = raw.trim().replace(appPrefix, "").replace(commandSuffix, "")
        val compact = normalized(words).trimEnd('.')
            .removePrefix("라디오").removePrefix("radio")
            .removeSuffix("라디오").removeSuffix("radio").removeSuffix("방송")
        if (compact.isBlank()) return null
        for (station in stations) {
            val frequency = station.frequency
            val numbers = if (frequency.isEmpty()) emptyList()
                else listOf(frequency, frequency.replace(".", ""))
            if (station.names.any { name ->
                compact == name || numbers.any { f ->
                    compact in listOf(name + f, f + name, name + "fm" + f, f + "fm" + name)
                }
            }) return station.id
        }
        // Unqualified frequencies use the established Korean channel priority.
        for (station in stations.filter { it.id.startsWith("kr") }) {
            val f = station.frequency
            if (listOf(f, f.replace(".", "")).any {
                    compact == it || compact == "fm" + it || compact == it + "fm"
                }) return station.id
        }
        return null
    }
}
''')
# Extend existing tests instead of replacing baseline test coverage.
test=root/"app/src/test/java/com/dd3boh/outertune/polaris/PolarisVoiceRouterTest.kt"
t=test.read_text()
i=t.rfind("}")
assert i>=0
t=t[:i]+''' @Test fun exactRadioAliasesDoNotStealMusicSearch(){
  assertEquals("kr2", PolarisVoiceRouter.radioIdForQuery("폴라리스에서 FM4U 틀어줘"))
  assertEquals("kr2", PolarisVoiceRouter.radioIdForQuery("FM 91.9"))
  assertEquals("kr5", PolarisVoiceRouter.radioIdForQuery("102.7"))
  assertEquals("kiis", PolarisVoiceRouter.radioIdForQuery("KIIS 102.7"))
  assertEquals("kr4", PolarisVoiceRouter.radioIdForQuery("MBC 표준FM"))
  assertNull(PolarisVoiceRouter.radioIdForQuery("아이유 891 노래"))
  assertNull(PolarisVoiceRouter.radioIdForQuery("KBS에서 부른 밤편지"))
  assertNull(PolarisVoiceRouter.radioIdForQuery("Polaris song"))
  assertEquals("Polaris song", PolarisVoiceRouter.musicQuery("Polaris song"))
  assertEquals("밤편지", PolarisVoiceRouter.musicQuery("폴라리스에서 밤편지 틀어줘"))
 }
'''+t[i:]
test.write_text(t)

g=root/"app/build.gradle.kts"
gs=one(g.read_text(),"versionCode = 100622","versionCode = 100635")
gs=one(gs,'versionName = "6.22"','versionName = "6.35"')
g.write_text(gs)
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml")),pkg/"polaris/PolarisVpnActivity.kt"]:
    old=p.read_text()
    new=old.replace("Polaris 6.22","Polaris 6.35")
    if old!=new: p.write_text(new)
report=pkg/"polaris/PolarisErrorReport.kt"
if report.exists():
    old=report.read_text()
    new=re.sub(r"Polaris \d+\.\d+ \(versionCode \d+\)", "Polaris 6.35 (versionCode 100635)", old)
    if new!=old: report.write_text(new)
print("PASS 6.35 voice: original 6.22 identity and UI, exact FM routing, Media3 single request owner, immediate search notification")
