package com.dd3boh.outertune.polaris
import org.junit.Assert.*
import org.junit.Test
class PolarisRadioRank701Test{
    @Test fun rankAndAllRegions(){
        val s=listOf(RadioCatalog.Station("b","95.9 B","KR"),RadioCatalog.Station("a","89.1 A","KR"),RadioCatalog.Station("l","102.7 L","LA"),RadioCatalog.Station("s","Gallery","SF"),RadioCatalog.Station("n","Z100","NY"))
        val groups=PolarisRadioRank701.order(mapOf("l" to 8L,"b" to 4L),listOf("s","a"),s)
        assertEquals(listOf("l","b","s"),groups.first().second)
        assertEquals(listOf("a","b"),groups[1].second)
        assertEquals(listOf("자주 듣는 방송","국내","Los Angeles","San Francisco","기타 해외"),groups.map{it.first})
        assertEquals(s.map{it.id}.toSet(),groups.drop(1).flatMap{it.second}.toSet())
    }
}
