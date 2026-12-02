package app.polaris.dualaccount
import org.junit.Test
import org.junit.Assert.assertEquals
class MixTest {
    @Test fun uniqueInterleaving(){
        fun t(id:String)=Track(id,id,"")
        assertEquals(listOf("1","2","4","3"),mix(listOf(t("1"),t("2"),t("3")),listOf(t("2"),t("4"))).map{it.id})
    }
    @Test fun onlyOneAccount(){
        val t=Track("a","a","")
        assertEquals(listOf(t),mix(emptyList(),listOf(t)))
    }
}
