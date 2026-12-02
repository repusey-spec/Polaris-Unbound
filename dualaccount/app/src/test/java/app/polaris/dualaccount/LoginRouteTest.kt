package app.polaris.dualaccount
import org.junit.Test
import org.junit.Assert.*
class LoginRouteTest {
    @Test fun httpsRedirectsDoNotDependOnHostAllowlist(){
        assertTrue(LoginRoute.allowsHttps("https","accounts.google.com"))
        assertTrue(LoginRoute.allowsHttps("https","consent.youtube.com"))
        assertTrue(LoginRoute.allowsHttps("https","redirect.example.org"))
        assertFalse(LoginRoute.allowsHttps("http","accounts.google.com"))
        assertFalse(LoginRoute.allowsHttps("https",null))
        assertFalse(LoginRoute.allowsHttps("file","accounts.google.com"))
        assertFalse(LoginRoute.isMusic("https","redirect.example.org"))
        assertFalse(LoginRoute.isMusic("https","music.youtube.com.example.org"))
    }
    @Test fun diagnosticsKeepHostNotUrl(){
        assertEquals("redirect.example.org",LoginRoute.diagnosticHost("redirect.example.org"))
        assertEquals("(none)",LoginRoute.diagnosticHost("https://example.org?secret=abc"))
        assertEquals("(none)",LoginRoute.diagnosticHost(null))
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
