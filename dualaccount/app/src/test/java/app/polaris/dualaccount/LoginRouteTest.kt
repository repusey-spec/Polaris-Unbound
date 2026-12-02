package app.polaris.dualaccount
import org.junit.Test
import org.junit.Assert.*
class LoginRouteTest {
    @Test fun trustedHostBoundary(){
        assertTrue(LoginRoute.trustedHost("accounts.google.com"))
        assertTrue(LoginRoute.trustedHost("consent.youtube.com"))
        assertTrue(LoginRoute.trustedHost("music.youtube.com"))
        assertFalse(LoginRoute.trustedHost("google.com.example.net"))
        assertFalse(LoginRoute.trustedHost("fakegoogle.com"))
        assertFalse(LoginRoute.trustedHost(null))
    }
    @Test fun musicOnlyAndAppLinks(){
        assertTrue(LoginRoute.isMusic("https","music.youtube.com"))
        assertFalse(LoginRoute.isMusic("http","music.youtube.com"))
        assertFalse(LoginRoute.isMusic("https","accounts.google.com"))
        assertTrue(LoginRoute.isAppLink("intent"))
        assertTrue(LoginRoute.isAppLink("market"))
        assertFalse(LoginRoute.isAppLink("https"))
    }
}
