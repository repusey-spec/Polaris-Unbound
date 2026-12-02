#!/usr/bin/env python3
"""7.01: direct streaming index and AA regional radio order. Keep native service and signer."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
host=root/"app/src/main/java/com/dd3boh/outertune"
def one(s,a,b):
    assert s.count(a)==1, (a[:160],s.count(a))
    return s.replace(a,b,1)
g=root/"app/build.gradle.kts"
s=g.read_text()
s=one(s,"versionCode = 100700","versionCode = 100701")
s=one(s,'versionName = "7.00"','versionName = "7.01"')
g.write_text(s)
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text();t=s.replace("Polaris 7.00","Polaris 7.01")
    if s!=t:p.write_text(t)
# Insert the actual native Compose destination, rather than a diagnostic launcher.
p=host/"MainActivity.kt"
s=p.read_text()
s=one(s,'                                    composable("polaris_radio") { PolarisRadioScreen(navController) }','''                                    composable("polaris_radio") { PolarisRadioScreen(navController) }
                                    composable("polaris_stream") {
                                        if (android.os.Build.VERSION.SDK_INT >= 28) {
                                            app.polaris.dualaccount.PolarisStreaming701(
                                                connection = polarisConnection,
                                                openLibrary = { navController.navigate(Screens.Library.route) },
                                                openSettings = { navController.navigate("settings") }
                                            )
                                        } else {
                                            androidx.compose.material3.Text("듀얼 계정은 Android 9 이상에서 지원됩니다.")
                                        }
                                    }''')
s=one(s,'''                                    else if (!radio && polarisRadioTab && !navController.popBackStack()) {
                                        navController.navigate(Screens.Home.route) { launchSingleTop = true }
                                    }''','''                                    else if (!radio && navBackStackEntry?.destination?.route != "polaris_stream") {
                                        if (android.os.Build.VERSION.SDK_INT >= 28) {
                                            if (!navController.popBackStack("polaris_stream", false)) {
                                                navController.navigate("polaris_stream") { launchSingleTop = true }
                                            }
                                        } else if (polarisRadioTab && !navController.popBackStack()) {
                                            navController.navigate(Screens.Home.route) { launchSingleTop = true }
                                        }
                                    }''')
p.write_text(s)
# Count only audible station sessions, not car browse taps. Suppress duplicate
# callbacks from transition/playing and short reconnections to the same station.
p=host/"polaris/PolarisLastSource.kt"
s=p.read_text()
s=one(s,'''        if (station != null) Polaris613Nav.remember(context,station)
        else Polaris613Nav.rememberPlayed(context,item)''','''        if (station != null) {
            Polaris613Nav.remember(context,station)
            PolarisRadioRank701.audible(context,station)
        } else {
            PolarisRadioRank701.music(context)
            Polaris613Nav.rememberPlayed(context,item)
        }''')
p.write_text(s)
p=host/"playback/MediaLibrarySessionCallback.kt"
s=p.read_text()
a=s.index("    private fun polaris613RadioMenu(): List<MediaItem> {")
b=s.index("    private suspend fun polaris613StreamingMenu()",a)
s=s[:a]+'''    private fun polaris613RadioMenu(): List<MediaItem> {
        val groups=com.dd3boh.outertune.polaris.PolarisRadioRank701.groups(context)
        val tile=MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_CATEGORY_GRID_ITEM
        return groups.flatMap { (heading, ids) ->
            ids.map { id ->
                val station=polarisRadio613(id)
                station.buildUpon().setMediaMetadata(station.mediaMetadata.buildUpon()
                    .setExtras(style(group=heading,single=tile)).build()).build()
            }
        }
    }

'''+s[b:]
p.write_text(s)
# Existing overseas time, live programme and native radio ID resolution stay intact.
print("PASS 7.01: native phone streaming route, grouped AA radio, audible station count")

# Install rank policy and isolated unit test into the reconstructed source.
import shutil
src=Path(__file__).resolve().parent
shutil.copy2(src/"RadioRank701.kt",host/"polaris/PolarisRadioRank701.kt")
shutil.copy2(src/"RadioRank701Test.kt",root/"app/src/test/java/com/dd3boh/outertune/polaris/PolarisRadioRank701Test.kt")
