package com.zionhuang.innertube

import kotlinx.serialization.json.*

data class DualBrowseRow(val id:String,val title:String,val detail:String)
data class DualBrowsePage(val rows:List<DualBrowseRow>,val next:List<String>,val recognized:Boolean,val seen:Int,val dropped:Int,val diagnostics:List<String> = emptyList())

/** Read-only parser for playlist library / song list responses, including modern append actions.
 * Never extracts account or authentication values; never traverses row menus as library entries. */
object DualBrowseParser {
    private fun JsonElement?.obj()=this as? JsonObject
    private fun JsonElement?.arr()=(this as? JsonArray).orEmpty()
    private fun JsonElement?.str()=(this as? JsonPrimitive)?.contentOrNull
    private fun JsonElement?.at(vararg keys:String):JsonElement? {
        var n=this
        for(k in keys)n=n.obj()?.get(k)
        return n
    }
    private fun JsonElement?.runs()=at("runs").arr()
    private fun JsonElement?.label()=runs().mapNotNull{it.at("text").str()}.joinToString("").ifBlank{at("simpleText").str().orEmpty()}
    private fun JsonElement?.col(i:Int)=at("flexColumns").arr().getOrNull(i).at("musicResponsiveListItemFlexColumnRenderer","text")
    private fun JsonElement?.endpoint()=at("navigationEndpoint")
    private fun JsonElement?.runEndpoint()=runs().firstOrNull()?.endpoint()
    private fun validId(id:String?)=id?.takeIf{it.length in 1..200 && it.matches(Regex("[A-Za-z0-9_-]+"))}
    fun parse(raw:String,playlists:Boolean):DualBrowsePage {
        val root=Json.parseToJsonElement(raw).obj() ?: error("InvalidBrowseResponse")
        val rows=mutableListOf<DualBrowseRow>()
        val next=linkedSetOf<String>()
        var recognized=false
        var seen=0
        var dropped=0
        val diagnostics=mutableListOf<String>()
        fun note(s:String){if(diagnostics.size<16)diagnostics.add(s.take(145))}
        fun addToken(t:String?){if(!t.isNullOrBlank()&&t.length<=20000)next.add(t)}
        fun row(r:JsonElement){
            seen++
            val main=r.col(0)
            val title=main.label().ifBlank{r.at("title").label()}
            val eps=listOfNotNull(r.endpoint(),main.runEndpoint(),r.at("title").runEndpoint(),
                r.at("thumbnailOverlay","musicItemThumbnailOverlayRenderer","content","musicPlayButtonRenderer","playNavigationEndpoint"),
                r.at("overlay","musicItemThumbnailOverlayRenderer","content","musicPlayButtonRenderer","playNavigationEndpoint"))
            if(playlists){
                val browse=eps.firstNotNullOfOrNull{it.at("browseEndpoint","browseId").str()}
                val type=eps.firstNotNullOfOrNull{it.at("browseEndpoint","browseEndpointContextSupportedConfigs","browseEndpointContextMusicConfig","pageType").str()}
                val watch=eps.firstNotNullOfOrNull{it.at("watchPlaylistEndpoint","playlistId").str()}
                val id=when {
                    type=="MUSIC_PAGE_TYPE_ALBUM" || browse?.startsWith("MPRE")==true -> null
                    browse?.startsWith("VL")==true -> validId(browse.removePrefix("VL"))
                    type=="MUSIC_PAGE_TYPE_PLAYLIST" -> validId(browse ?: watch)
                    watch=="LM" || watch?.startsWith("PL")==true -> validId(watch)
                    else -> null
                }
                // Keep diagnostics local, no account IDs, continuation tokens, or credentials.
                val kind=when {
                    type=="MUSIC_PAGE_TYPE_ALBUM" || browse?.startsWith("MPRE")==true -> "album"
                    id=="LM" -> "liked"
                    id!=null -> "playlist"
                    browse?.startsWith("FE")==true -> "navigation"
                    else -> "unknown"
                }
                val clean=title.replace(Regex("[\\r\\n\\t]")," ").take(65)
                if(id!=null&&title.isNotBlank()){
                    rows.add(DualBrowseRow(id,title,r.col(1).label().ifBlank{r.at("subtitle").label()}))
                    note("kept "+kind+" title="+clean)
                }else{
                    dropped++
                    note("dropped "+kind+" title="+clean+" browse="+(browse!=null)+" watch="+(watch!=null))
                }
            }else{
                val id=validId(r.at("playlistItemData","videoId").str()
                    ?:eps.firstNotNullOfOrNull{it.at("watchEndpoint","videoId").str()})
                if(id!=null&&title.isNotBlank())rows.add(DualBrowseRow(id,title,r.col(1).label().ifBlank{r.at("subtitle").label()}))
                else {dropped++;note("dropped song titlePresent="+title.isNotBlank()+" idPresent="+(id!=null))}
            }
        }
        val containers=setOf("gridRenderer","gridContinuation","musicShelfRenderer","musicShelfContinuation","musicPlaylistShelfRenderer","musicPlaylistShelfContinuation","appendContinuationItemsAction","reloadContinuationItemsCommand","sectionListContinuation","musicShelfContinuation")
        val skip=setOf("menu","header","navigationEndpoint","thumbnail","thumbnailRenderer","thumbnailOverlay","overlay","responseContext","trackingParams","accessibility","musicCarouselShelfRenderer","musicImmersiveCarouselShelfRenderer")
        fun walk(n:JsonElement?,depth:Int){
            if(depth>64)return
            when(n){
                is JsonArray->n.forEach{walk(it,depth+1)}
                is JsonObject->for((k,v) in n){
                    when(k){
                        "musicTwoRowItemRenderer","musicResponsiveListItemRenderer"->{recognized=true;row(v)}
                        "continuationItemRenderer"->addToken(v.at("continuationEndpoint","continuationCommand","token").str())
                        "nextContinuationData","nextRadioContinuationData","reloadContinuationData"->addToken(v.at("continuation").str())
                        in skip->Unit
                        else->{if(k in containers)recognized=true;walk(v,depth+1)}
                    }
                }
                else->Unit
            }
        }
        for(k in listOf("contents","continuationContents","onResponseReceivedActions","onResponseReceivedCommands","onResponseReceivedEndpoints"))walk(root[k],0)
        return DualBrowsePage(rows,next.toList(),recognized,seen,dropped,diagnostics)
    }
}
