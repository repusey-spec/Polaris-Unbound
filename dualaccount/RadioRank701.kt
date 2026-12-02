package com.dd3boh.outertune.polaris

import android.content.Context

/** Ranking by genuine audible session starts; previous MRU data is a tie-breaker only. */
object PolarisRadioRank701 {
    private const val STORE="polaris_radio_frequency_701"
    @Synchronized fun audible(context:Context,id:String){
        if(RadioCatalog.find(id)==null)return
        val prefs=context.getSharedPreferences(STORE,Context.MODE_PRIVATE)
        val now=System.currentTimeMillis()
        val previous=prefs.getString("last",null)
        val then=prefs.getLong("lastAt",0)
        if(previous==id&&now-then in 0 until 600_000L)return
        val count=prefs.getLong("count:"+id,0).coerceAtMost(Long.MAX_VALUE-1)
        prefs.edit().putLong("count:"+id,count+1).putString("last",id).putLong("lastAt",now).apply()
    }
    @Synchronized fun music(context:Context){
        val p=context.getSharedPreferences(STORE,Context.MODE_PRIVATE)
        if(p.contains("last"))p.edit().remove("last").apply()
    }
    fun order(counts:Map<String,Long>,recent:List<String>,stations:List<RadioCatalog.Station>):List<Pair<String,List<String>>>{
        val ids=stations.map{it.id}
        val top=(counts.filter{it.key in ids&&it.value>0}.keys+recent.filter{it in ids}).distinct()
            .sortedWith(compareByDescending<String>{counts[it]?:0L}.thenBy{recent.indexOf(it).let{i->if(i<0)Int.MAX_VALUE else i}}.thenBy{it}).take(3)
        fun frequency(s:RadioCatalog.Station)=Regex("""\d+(?:\.\d+)?""").find(s.title)?.value?.toDoubleOrNull()?:Double.MAX_VALUE
        val result=mutableListOf<Pair<String,List<String>>>()
        if(top.isNotEmpty())result.add("자주 듣는 방송" to top)
        val domestic=stations.filter{it.region=="KR"}.sortedBy(::frequency).map{it.id}
        if(domestic.isNotEmpty())result.add("국내" to domestic)
        val la=stations.filter{it.region=="LA"}.sortedBy(::frequency).map{it.id}
        if(la.isNotEmpty())result.add("Los Angeles" to la)
        val sf=stations.filter{it.region=="SF"}.map{it.id}
        if(sf.isNotEmpty())result.add("San Francisco" to sf)
        val other=stations.filter{it.region !in setOf("KR","LA","SF")}.map{it.id}
        if(other.isNotEmpty())result.add("기타 해외" to other)
        return result
    }
    fun groups(context:Context):List<Pair<String,List<String>>>{
        val p=context.getSharedPreferences(STORE,Context.MODE_PRIVATE)
        val stations=RadioCatalog.stations
        return order(stations.associate{it.id to p.getLong("count:"+it.id,0)},Polaris613Nav.recent(context),stations)
    }
}
