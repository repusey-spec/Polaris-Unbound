from pathlib import Path
import sys
r=Path(sys.argv[1]); h=r/'app/src/main/java/com/dd3boh/outertune/polaris'
s=(h/'PolarisVpnActivity.kt').read_text()
assert 'authTokenLogin(u, false)' in s and 'authTokenLogin(u, true)' not in s
assert 'puzzle.setPuzzle(background, piece, top)' in s
assert 'val moved = puzzle.submission()' in s
assert 'api.logUserIn(u, p, two, t.token, response, trailX, trailY)' in s
assert 'tray' not in s
s=(h/'PolarisPuzzle808.kt').read_text()
assert 'MotionEvent.ACTION_MOVE' in s and 'getHistoricalX' in s and 'MotionEvent.ACTION_UP' in s
assert 'if (!ready) null' in s and 'canvas.drawBitmap' in s
assert 'versionCode = 100808' in (r/'app/build.gradle.kts').read_text()
print('8.08 source contracts passed: official image puzzle, genuine gesture, original-coordinate submission')
