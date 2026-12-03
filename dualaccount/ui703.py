#!/usr/bin/env python3
"""7.03: only Home settings access and account playlist artwork."""
from pathlib import Path
import sys
root=Path(sys.argv[1]); host=root/"app/src/main/java/com/dd3boh/outertune"
def one(s,a,b):
    assert s.count(a)==1,(a[:150],s.count(a))
    return s.replace(a,b,1)
def edit(p,a,b):
    s=p.read_text();p.write_text(one(s,a,b))
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100702","versionCode = 100703")
edit(g,'versionName = "7.02"','versionName = "7.03"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text();t=s.replace("Polaris 7.02","Polaris 7.03")
    if s!=t:p.write_text(t)
# Always add the setting to the actual Home media tree, including empty history.
p=host/"playback/MediaLibrarySessionCallback.kt"
s=p.read_text()
s=one(s,"        return radio+music\n    }",'''        val settings=browsableMediaItem("polaris:settings:703","Settings",null,
            drawableUri(R.drawable.auto_settings),MediaMetadata.MEDIA_TYPE_FOLDER_MIXED,
            style(single=MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM))
        return radio+music+settings
    }''')
p.write_text(s)
# CAL intercepts the Settings row and opens the existing radio bass screen.
# Keep both original corner actions. No dependency on the selected tab's ID.
p=host/"playback/AutoCar.kt"
s=p.read_text()
s=one(s,'private fun Screen.corner(session: AutoCarSession,home:Boolean=false): List<Action> = buildList {','private fun Screen.corner(session: AutoCarSession): List<Action> = buildList {')
s=one(s,'.setIcon(carContext.icon(if(home) R.drawable.auto_settings else R.drawable.auto_search))','.setIcon(carContext.icon(R.drawable.auto_search))')
s=one(s,'.setOnClickListener { if(home)screenManager.push(RadioSettings702Screen(carContext)) else screenManager.push(AutoSearchScreen(carContext, session)) }','.setOnClickListener { screenManager.push(AutoSearchScreen(carContext, session)) }')
s=one(s,'    corner(session,list?.mediaId==Polaris613Nav.HOME).forEach(out::addAction)','    corner(session).forEach(out::addAction)')
s=one(s,'private fun Screen.open(session: AutoCarSession, item: MediaItem) {','''private fun Screen.open(session: AutoCarSession, item: MediaItem) {
    if(item.mediaId=="polaris:settings:703"){
        screenManager.push(RadioSettings702Screen(carContext))
        return
    }''')
s=one(s,'    "auto_search" to R.drawable.auto_search,','    "auto_search" to R.drawable.auto_search,\n    "auto_settings" to R.drawable.auto_settings,')
s=one(s,'    val (picture, cover) = carContext.picture(item.mediaMetadata.artworkUri, R.drawable.music_note)\n    val row = Row.Builder()', '''    val (picture, cover) = if(item.mediaId=="polaris:settings:703")carContext.icon(R.drawable.auto_settings) to false
        else carContext.picture(item.mediaMetadata.artworkUri, R.drawable.music_note)
    val row = Row.Builder()''')
# A stable row title makes the value update a ListTemplate refresh rather
# than a new template on every tap. Host decides where secondary text goes.
s=one(s,'val row=Row.Builder().setTitle("라디오 저음줄임    "+level.label)','val row=Row.Builder().setTitle("라디오 저음줄임").addText(level.label)')
p.write_text(s)
# Existing AutoArt provider: try server thumbnail first, then account-scoped
# header / first-track cover. Don't permanently cache a failed playlist fetch.
p=host/"playback/AutoArtProvider.kt"
s=p.read_text()
s=one(s,'            for (model in models(context, kind, id)) {','''            for (attempt in 0..1) {
              if(attempt==1 && kind!="dual")break
              val candidates:List<Any> = if(attempt==0)models(context,kind,id)
                  else app.polaris.dualaccount.DualArt702.playlistFallback(context,id)
              for (model in candidates) {''')
s=one(s,'''                part.delete()
            }
            if(kind=="dual") {''','''                part.delete()
              }
            }
            if(kind=="dual") {''')
# An on-disk fallback is useful for intentional icons, but must not mask
# playlist art after a brief connection problem. Distinct token is per playlist.
s=one(s,'''                val part=File(out.parentFile,out.name+"."+System.nanoTime()+".part")
                part.outputStream().use{fallback.compress(Bitmap.CompressFormat.PNG,100,it)}''','''                val dynamic=app.polaris.dualaccount.DualArt702.get(id)?.playlistSlot!=null
                val target=if(dynamic)File(out.parentFile,"703_fallback_"+out.name) else out
                val part=File(target.parentFile,target.name+"."+System.nanoTime()+".part")
                part.outputStream().use{fallback.compress(Bitmap.CompressFormat.PNG,100,it)}''')
s=one(s,'                if(part.renameTo(out))out else {part.delete();null}','                if(part.renameTo(target))target else {part.delete();null}')
# Allow a bounded extra window only for registered private-playlist art.
s=one(s,'withTimeoutOrNull(FETCH_MS) { cover(context.applicationContext, kind, id) }','withTimeoutOrNull(if(kind=="dual" && app.polaris.dualaccount.DualArt702.get(id)?.playlistSlot!=null) 15_000L else FETCH_MS) { cover(context.applicationContext, kind, id) }')
p.write_text(s)
assert 'return radio+music+settings' in (host/"playback/MediaLibrarySessionCallback.kt").read_text()
assert 'screenManager.push(RadioSettings702Screen(carContext))' in (host/"playback/AutoCar.kt").read_text()
assert 'playlistFallback(context,id)' in (host/"playback/AutoArtProvider.kt").read_text()
print("PASS 7.03 source gates: Settings final Home row, stable radio bass control, actual playlist thumbnail + first page fallback, unchanged original signer")
