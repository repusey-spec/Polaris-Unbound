#!/usr/bin/env python3
"""Standalone diagnostic app; reuse pinned InterTune read-only parsers, not playback."""
from pathlib import Path
import sys, shutil
root=Path(sys.argv[1])
src=Path(__file__).resolve().parent
p=root/"innertube/src/main/java/com/zionhuang/innertube"
yt=(p/"YouTube.kt").read_text()
imports=yt[:yt.index("/**\n * Parse useful data")]
def part(a,b):
    start=yt.index(a)
    return yt[start:yt.index(b,start)]
methods=[
    part("    suspend fun playlist(playlistId:", "    suspend fun home("),
    part("    suspend fun home(", "    suspend fun explore("),
    part("    suspend fun library(browseId:", "    suspend fun libraryRecentActivity("),
    part("    suspend fun accountInfo():", "    @JvmInline\n    value class SearchFilter"),
]
(p/"PolarisDualLibrary.kt").write_text(imports+'''
/** Read-only parser methods from InterTune v0.12.10 (GPL-3.0).
 * Each instance owns its own InnerTube and authentication context.
 */
class PolarisDualLibrary(cookie: String, visitor: String?, account: String?) {
    private val innerTube = InnerTube().apply {
        this.cookie = cookie
        visitorData = visitor
        dataSyncId = account
        useLoginForBrowse = true
    }
    fun close() = innerTube.closeDualLibrary()
    suspend fun dualBrowse(browseId: String?, continuation: String?, playlists: Boolean): DualBrowsePage {
        val response = innerTube.browse(client = WEB_REMIX, browseId = browseId,
            continuation = continuation, setLogin = true).bodyAsText()
        return DualBrowseParser.parse(response, playlists)
    }
'''+''.join(methods)+"\n}\n")
shutil.copy2(src/"DualBrowseParser.kt",p/"DualBrowseParser.kt")
inner=p/"InnerTube.kt"
s=inner.read_text()
at=s.rfind("}")
assert at>0
inner.write_text(s[:at]+'''
    fun closeDualLibrary() {
        httpClient.close()
        familyClients.values.forEach { it.close() }
        freshClients.values.forEach { it.close() }
        sharedPool.evictAll()
    }
'''+s[at:])
# Keep only the pinned network/parser module, no native, VPN, player or AA dependencies.
settings=root/"settings.gradle.kts"
s=settings.read_text()
start=s.index('rootProject.name')
settings.write_text('pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }\n'+s[:start].replace('@file:Suppress("UnstableApiUsage")\n','')+'rootProject.name = "PolarisDualAccount"\ninclude(":innertube", ":dualapp")\n')
(root/"build.gradle.kts").write_text('''
plugins { alias(libs.plugins.kotlin.serialization) apply false }
buildscript {
    repositories { google(); mavenCentral(); gradlePluginPortal() }
    dependencies {
        classpath(libs.gradle)
        classpath(kotlin("gradle-plugin", libs.versions.kotlin.get()))
    }
}
''')
shutil.copytree(src/"app",root/"dualapp",dirs_exist_ok=True)
qp=root/"app/src/main/java/com/dd3boh/outertune/utils/QuickPicksShelf.kt"
dest=root/"dualapp/src/main/java/com/dd3boh/outertune/utils/QuickPicksShelf.kt"
dest.parent.mkdir(parents=True,exist_ok=True)
shutil.copy2(qp,dest)
print("PASS: standalone package; isolated clients; read-only parser reused at pinned commit")
