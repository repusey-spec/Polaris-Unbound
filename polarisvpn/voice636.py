#!/usr/bin/env python3
"""6.36: 6.22 voice response path, 6.34 non-voice baseline, immutable VPN/diagnostics."""
from pathlib import Path
import hashlib
import sys
root=Path(sys.argv[1])
pkg=root/"app/src/main/java/com/dd3boh/outertune"
def one(s,a,b):
    assert s.count(a)==1, f"anchor {a[:120]!r}: {s.count(a)}"
    return s.replace(a,b,1)
def snapshot():
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (root/"app/src").rglob("*") if p.is_file()}
before=snapshot()
cb=pkg/"playback/MediaLibrarySessionCallback.kt"
s=cb.read_text()
# Reuse 6.22 immediate search acknowledgement and 6.35 tested single-seed response.
# Retain all 6.34 controller/session lifecycle and resource diagnostics.
s=one(s,"            is SearchPlay.Radio -> polarisSearchQueue(plan.seed, found, title)",
        "            is SearchPlay.Radio -> startVoiceSeed(plan.seed, title)")
a=s.index("    private suspend fun polarisSearchQueue(")
b=s.index("\n    /**",a)
s=s[:a]+'''    private fun startVoiceSeed(seed: Song, title: String): MediaItemsWithStartPosition? {
        val song = seed.toMediaMetadata()
        PolarisErrorReport.record("AA-search-queue size=1 recommended=false seed-only=true")
        return startExternalQueue(listOf(song.toMediaItem()), 0, C.TIME_UNSET,
            title, continuation = song.id, origin = PlayOrigin.SEARCH)
    }
'''+s[b:]
s=one(s,"    private val polarisSearchMutex = kotlinx.coroutines.sync.Mutex()\n","")
s=one(s,'''    private suspend fun findForCar(query: String): CarFound =
        polarisSearchMutex.withLock { findForCarLocked(query) }

    private suspend fun findForCarLocked(query: String): CarFound {''',
        "    private suspend fun findForCar(query: String): CarFound {")
s=one(s,"import kotlinx.coroutines.sync.withLock\n","")
s=one(s,"    private var polarisCountJob: kotlinx.coroutines.Job? = null\n\n","")
a=s.index("        polarisCountJob?.cancel()")
b=s.index("        return Futures.immediateFuture(LibraryResult.ofVoid())",a)
s=s[:a]+'''        session.notifySearchResultChanged(browser, query, 1, params)
        PolarisErrorReport.record("AA-search-count=1 immediate-ack=true")
'''+s[b:]
for marker in ("AA-controller-disconnect", "AA-controller-connect", "AA-set-items",
               "AA-set-result", "AA-search source=", "AA-get-search", "fun polarisDispose",
               "PolarisRadioPlaylist.selection"):
    assert marker in s, marker
assert "polarisSearchMutex" not in s and "polarisCountJob" not in s
assert "service.playQueue(YouTubeQueue.radio(song)" not in s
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

# Only package version and visible app label; no VPN activity or network files.
g=root/"app/build.gradle.kts"
gs=one(g.read_text(),"versionCode = 100634","versionCode = 100636")
gs=one(gs,'versionName = "6.34"','versionName = "6.36"')
g.write_text(gs)
metadata=[root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]
for p in metadata:
    s=p.read_text()
    n=s.replace("Polaris 6.34","Polaris 6.36")
    if n!=s: p.write_text(n)
after=snapshot()
allowed={p.relative_to(root).as_posix() for p in [cb,router,test,*metadata]}
changed={k for k in before.keys()|after.keys() if before.get(k)!=after.get(k)}
assert changed <= allowed, f"Unexpected changed files: {changed-allowed}"
for k in sorted(changed): print("VOICE/METADATA ONLY:",k)
protected=[k for k in before if any(t.lower() in k.lower() for t in
    ("vpn","windscribe","routeip","directradio","protectedsocket","radiohttp","errorreport","resourcediagnostics","MusicService.kt","StreamAddresses.kt","SessionPlayer.kt"))]
assert len(protected)>0
assert all(before[k]==after.get(k) for k in protected), "Protected file changed"
print(f"PASS: {len(protected)} protected source files byte-identical to reconstructed 6.34; all other non-voice files unchanged.")
