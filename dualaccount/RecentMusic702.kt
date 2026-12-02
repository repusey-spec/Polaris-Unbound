package com.dd3boh.outertune.polaris

import android.content.Context
import android.net.Uri
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import org.json.JSONArray
import org.json.JSONObject

object RecentMusic702 {
    private fun prefs(ctx:Context)=ctx.getSharedPreferences("polaris_recent_music_702",Context.MODE_PRIVATE)
    private fun saved(ctx:Context)=runCatching{JSONArray(prefs(ctx).getString("items","[]"))}.getOrDefault(JSONArray())
    @Synchronized fun remember(ctx:Context,item:MediaItem){
        val title=item.mediaMetadata.title?.toString()?.trim().orEmpty()
        if(item.mediaId.isBlank()||title.isBlank()||PolarisRadioRequests.stationId(item)!=null)return
        val old=saved(ctx);val arr=JSONArray()
        arr.put(JSONObject().put("id",item.mediaId).put("title",title).put("artist",item.mediaMetadata.artist?.toString().orEmpty()).put("art",item.mediaMetadata.artworkUri?.toString().orEmpty()))
        for(i in 0 until old.length()){
            val o=old.optJSONObject(i)?:continue
            if(o.optString("id")!=item.mediaId&&arr.length()<2)arr.put(o)
        }
        prefs(ctx).edit().putString("items",arr.toString()).apply()
        changes.value++
    }
    val changes=kotlinx.coroutines.flow.MutableStateFlow(0L)
    @Synchronized fun recent(ctx:Context):List<MediaItem>{
        val arr=saved(ctx)
        return (0 until arr.length()).mapNotNull{i->
            val o=arr.optJSONObject(i)?:return@mapNotNull null
            MediaItem.Builder().setMediaId(o.optString("id")).setMediaMetadata(MediaMetadata.Builder()
                .setTitle(o.optString("title")).setArtist(o.optString("artist"))
                .setArtworkUri(o.optString("art").takeIf{it.isNotBlank()}?.let(Uri::parse))
                .setIsBrowsable(false).setIsPlayable(true).build()).build()
        }
    }
}
