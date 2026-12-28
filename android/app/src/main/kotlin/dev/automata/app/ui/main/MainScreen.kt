package dev.automata.app.ui.main

import android.app.DownloadManager
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.util.Base64
import android.view.HapticFeedbackConstants
import android.view.View
import android.view.ViewGroup
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import androidx.activity.compose.BackHandler
import androidx.activity.compose.LocalActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imeAnimationTarget
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.google.zxing.client.android.Intents
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import dev.automata.app.R
import dev.automata.app.ScanActivity
import dev.automata.app.data.ConnectionConfig
import dev.automata.app.data.ConnectionParser
import dev.automata.app.data.ConnectionStore
import dev.automata.app.data.ProbeResult
import dev.automata.app.data.findPc
import dev.automata.app.data.probeServer
import dev.automata.app.data.reconnect
import dev.automata.app.ui.theme.AutomataPalette
import dev.automata.app.ui.theme.Cormorant
import dev.automata.app.ui.theme.Grotesk
import dev.automata.app.ui.theme.LocalPalette
import dev.automata.app.ui.theme.Plex
import dev.automata.app.ui.theme.ThemeStore
import java.util.UUID
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.net.URI

@Composable
fun AutomataAppScreen() {
    val context = LocalContext.current
    val store = remember(context) { ConnectionStore(context) }
    var activeConfig by remember { mutableStateOf(store.load()) }
    var showConnectForm by remember { mutableStateOf(activeConfig == null) }
    var initialUrlOverride by remember { mutableStateOf<String?>(null) }
    var searching by remember { mutableStateOf(activeConfig?.alternates?.isNotEmpty() == true) }
    var attempt by remember { mutableIntStateOf(0) }

    if (showConnectForm || activeConfig == null) {
        ConnectScreen(
            existing = activeConfig,
            recentHosts = store.recentHosts(),
            onConnected = { cfg, loadUrl ->
                store.save(cfg)
                activeConfig = cfg
                initialUrlOverride = loadUrl
                searching = false
                showConnectForm = false
            },
            onCancel = if (activeConfig != null) {
                { showConnectForm = false }
            } else {
                null
            },
        )
    } else {
        // The PC's address changes with the network, so look for it when the app opens and on Retry.
        LaunchedEffect(attempt) {
            if (searching) {
                val saved = activeConfig!!
                val found = reconnect(saved)
                if (found != saved) {
                    store.save(found)
                    activeConfig = found
                }
                searching = false
            }
        }
        if (searching) {
            FindingScreen()
        } else {
            val cfg = activeConfig!!
            AutomataBrowserScreen(
                config = cfg,
                startUrl = initialUrlOverride ?: rememberStartUrl(cfg),
                onRetry = if (cfg.alternates.isEmpty()) {
                    null
                } else {
                    {
                        initialUrlOverride = null
                        searching = true
                        attempt++
                    }
                },
                onSwitchPc = { showConnectForm = true },
            )
        }
    }
}

private fun rememberStartUrl(config: ConnectionConfig): String {
    val cookie = CookieManager.getInstance().getCookie(config.baseUrl).orEmpty()
    return if (cookie.contains("automata_token=") || config.pairCode.isBlank()) {
        config.homeUrl
    } else {
        config.pairUrl
    }
}

@Composable
private fun FindingScreen() {
    val k = LocalPalette.current
    Column(
        modifier = Modifier.fillMaxSize().paperGrid().padding(28.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp, Alignment.CenterVertically),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        AutomataLogo(modifier = Modifier.size(72.dp))
        Eyebrow("Finding your PC", color = k.muted)
    }
}

@Composable
internal fun ConnectScreen(
    existing: ConnectionConfig?,
    recentHosts: List<String>,
    onConnected: (ConnectionConfig, String) -> Unit,
    onCancel: (() -> Unit)?,
) {
    val k = LocalPalette.current
    val clipboard = LocalClipboardManager.current
    val scope = rememberCoroutineScope()

    var addressInput by remember(existing) {
        mutableStateOf(existing?.baseUrl.orEmpty())
    }
    var pairCodeInput by remember(existing) {
        mutableStateOf(existing?.pairCode.orEmpty())
    }
    var connecting by remember { mutableStateOf(false) }
    var errorMessage by remember { mutableStateOf<String?>(null) }
    // A pasted or scanned link can hold more addresses than the field shows.
    var pasted by remember { mutableStateOf<ConnectionConfig?>(null) }

    fun connect(link: ConnectionConfig) {
        if (connecting) return
        errorMessage = null
        connecting = true
        scope.launch {
            val found = if (link.alternates.isEmpty()) null else findPc(link)
            if (link.alternates.isNotEmpty() && found == null) {
                connecting = false
                errorMessage = "Couldn't reach the PC at any of its addresses. Check that Automata is running with " +
                    "Phone access on, and that this phone is on the same Wi-Fi or signed in to Tailscale. " +
                    "If you made a new link since, scan the code again."
            } else {
                val cfg = found ?: link
                when (val probe = probeServer(cfg)) {
                    is ProbeResult.Ready -> {
                        connecting = false
                        val target = if (probe.requiresPairing) cfg.pairUrl else cfg.homeUrl
                        onConnected(cfg, target)
                    }
                    is ProbeResult.Failed -> {
                        connecting = false
                        errorMessage = probe.message
                    }
                }
            }
        }
    }

    fun submitConnection() {
        ConnectionParser.parse(addressInput, pairCodeInput).onFailure { err ->
            errorMessage = err.message ?: "Check the PC address."
        }.onSuccess { typed ->
            val same = pasted?.takeIf { it.baseUrl == typed.baseUrl && it.pairCode == typed.pairCode }
            connect(same ?: typed)
        }
    }

    val scanner = rememberLauncherForActivityResult(ScanContract()) { result ->
        val text = result.contents
        if (text == null) {
            if (result.originalIntent?.hasExtra(Intents.Scan.MISSING_CAMERA_PERMISSION) == true) {
                errorMessage = "Scanning needs the camera. Allow it in Android's app settings, or paste the link instead."
            }
            return@rememberLauncherForActivityResult
        }
        val link = ConnectionParser.parse(text).getOrNull()
        if (link == null || link.pairCode.isBlank()) {
            errorMessage = "That isn't an Automata code. Scan the one in Settings → Phone access on the PC."
        } else {
            addressInput = link.baseUrl
            pairCodeInput = link.pairCode
            pasted = link
            connect(link)
        }
    }

    fun scan() {
        errorMessage = null
        scanner.launch(
            ScanOptions()
                .setCaptureActivity(ScanActivity::class.java)
                .setDesiredBarcodeFormats(ScanOptions.QR_CODE)
                .setPrompt("Point at the code in Settings → Phone access")
                .setBeepEnabled(false)
                .setOrientationLocked(false),
        )
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .paperGrid()
            .statusBarsPadding()
            .navigationBarsPadding()
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 24.dp, vertical = 20.dp),
        verticalArrangement = Arrangement.spacedBy(22.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            AutomataLogo(modifier = Modifier.size(30.dp))
            Eyebrow("Automata", color = k.ink)
            Spacer(Modifier.weight(1f))
            if (onCancel != null) TextAction("Back", onClick = onCancel)
        }

        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(
                text = "Connect to your PC",
                color = k.ink,
                fontFamily = Cormorant,
                fontWeight = FontWeight.Medium,
                fontSize = 38.sp,
                lineHeight = 40.sp,
            )
            Text(
                text = "Your chats, models and notes stay on the PC. This phone opens them over Wi-Fi or Tailscale.",
                color = k.muted,
                fontSize = 15.sp,
                lineHeight = 22.sp,
            )
        }

        Column(
            modifier = Modifier.fillMaxWidth().card().padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Eyebrow("How to pair")
            listOf(
                "On the PC, open Automata, go to Settings → Phone access and turn it on.",
                "Scan the code it shows.",
                "On the same Wi-Fi, that's all. To use Automata anywhere, follow the Tailscale steps on that page.",
            ).forEachIndexed { i, step ->
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Text("%02d".format(i + 1), color = k.faint, fontFamily = Plex, fontSize = 12.sp, lineHeight = 20.sp)
                    Text(step, color = k.ink, fontSize = 14.sp, lineHeight = 20.sp)
                }
            }
        }

        HotButton(
            text = if (connecting) "Finding the PC…" else "Scan the code on your PC",
            onClick = { scan() },
            enabled = !connecting,
            busy = connecting,
            modifier = Modifier.fillMaxWidth(),
        )

        if (!errorMessage.isNullOrBlank()) {
            Row(
                modifier = Modifier.fillMaxWidth().card(border = k.danger.copy(alpha = 0.5f)).padding(14.dp),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Box(Modifier.padding(top = 6.dp)) { Diamond(k.danger) }
                Text(
                    text = errorMessage!!,
                    color = k.danger,
                    fontSize = 14.sp,
                    lineHeight = 20.sp,
                )
            }
        }

        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Eyebrow("Or use a link", color = k.muted)
                TextAction("Paste link", strong = true, onClick = {
                    val text = clipboard.getText()?.text?.trim().orEmpty()
                    if (text.isNotEmpty()) {
                        ConnectionParser.parse(text).onSuccess { cfg ->
                            addressInput = cfg.baseUrl
                            pasted = cfg
                            if (cfg.pairCode.isNotEmpty()) pairCodeInput = cfg.pairCode
                            errorMessage = null
                        }.onFailure {
                            addressInput = text
                        }
                    }
                })
            }

            OutlinedTextField(
                value = addressInput,
                onValueChange = {
                    addressInput = it
                    errorMessage = null
                },
                modifier = Modifier.fillMaxWidth(),
                placeholder = { Text("http://192.168.1.42:8786/pair?code=…", fontFamily = Plex, fontSize = 13.sp) },
                textStyle = TextStyle(fontFamily = Plex, fontSize = 14.sp),
                singleLine = true,
                shape = Corner,
                keyboardOptions = KeyboardOptions(
                    keyboardType = KeyboardType.Uri,
                    imeAction = ImeAction.Next,
                ),
                colors = automataFieldColors(),
            )

            OutlinedTextField(
                value = pairCodeInput,
                onValueChange = {
                    pairCodeInput = it
                    errorMessage = null
                },
                modifier = Modifier.fillMaxWidth(),
                label = { Text("Pair code, if it isn't in the link") },
                textStyle = TextStyle(fontFamily = Plex, fontSize = 14.sp),
                singleLine = true,
                shape = Corner,
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                keyboardActions = KeyboardActions(onDone = { submitConnection() }),
                colors = automataFieldColors(),
            )
        }

        if (recentHosts.isNotEmpty()) {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Eyebrow("Recent PCs", color = k.muted)
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    recentHosts.forEach { host ->
                        Row(
                            modifier = Modifier
                                .card()
                                .clickable {
                                    addressInput = host
                                    errorMessage = null
                                }
                                .padding(horizontal = 10.dp, vertical = 8.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Diamond(k.faint, size = 6.dp, hollow = true)
                            Text(
                                text = host.removePrefix("http://").removePrefix("https://"),
                                color = k.ink,
                                fontSize = 12.sp,
                                fontFamily = Plex,
                            )
                        }
                    }
                }
            }
        }

        PlainButton("Connect to PC", onClick = { submitConnection() }, modifier = Modifier.fillMaxWidth())
    }
}

@Composable
private fun AutomataLogo(modifier: Modifier = Modifier) {
    Image(painterResource(R.drawable.automata_face), contentDescription = null, modifier = modifier)
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun AutomataBrowserScreen(
    config: ConnectionConfig,
    startUrl: String,
    onRetry: (() -> Unit)?,
    onSwitchPc: () -> Unit,
) {
    val k = LocalPalette.current
    val context = LocalContext.current
    var webViewRef by remember { mutableStateOf<WebView?>(null) }
    var progress by remember { mutableFloatStateOf(0f) }
    var loading by remember { mutableStateOf(true) }
    var mainFrameError by remember { mutableStateOf<String?>(null) }
    var pendingFileUpload by remember { mutableStateOf<ValueCallback<Array<Uri>>?>(null) }
    var repaired by remember { mutableStateOf(false) }
    val bridge = remember { AppBridge(context.applicationContext) }

    val filePicker = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenMultipleDocuments(),
    ) { uris ->
        pendingFileUpload?.onReceiveValue(uris.takeIf { it.isNotEmpty() }?.toTypedArray())
        pendingFileUpload = null
    }

    // Back closes the page's open sheet or menu, then goes up a page, then leaves the app running
    // behind. The page decides; one from an older Automata can't, so there it follows the history.
    val activity = LocalActivity.current
    BackHandler {
        val view = webViewRef
        if (view == null || mainFrameError != null) {
            activity?.moveTaskToBack(true)
        } else {
            view.evaluateJavascript("window.automataBack ? automataBack() : null") { answer ->
                when {
                    answer == "true" -> Unit
                    answer == "null" && view.canGoBack() -> view.goBack()
                    else -> activity?.moveTaskToBack(true)
                }
            }
        }
    }

    DisposableEffect(Unit) {
        onDispose {
            pendingFileUpload?.onReceiveValue(null)
            pendingFileUpload = null
            bridge.view = null
            webViewRef?.destroy()
            webViewRef = null
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(k.paper)
            .statusBarsPadding()
            .navigationBarsPadding()
            // Takes the keyboard's final height as soon as it starts to move. Following it frame by
            // frame would lay the whole page out again each time; the page slides its message box itself.
            .windowInsetsPadding(WindowInsets.imeAnimationTarget),
    ) {
        Box(modifier = Modifier.weight(1f).fillMaxWidth()) {
            AndroidView(
                modifier = Modifier.fillMaxSize(),
                factory = { ctx ->
                    WebView(ctx).apply {
                        layoutParams = ViewGroup.LayoutParams(
                            ViewGroup.LayoutParams.MATCH_PARENT,
                            ViewGroup.LayoutParams.MATCH_PARENT,
                        )
                        setBackgroundColor(k.paper.toArgb())
                        val webView = this
                        CookieManager.getInstance().apply {
                            setAcceptCookie(true)
                            setAcceptThirdPartyCookies(webView, true)
                        }
                        settings.apply {
                            javaScriptEnabled = true
                            domStorageEnabled = true
                            databaseEnabled = true
                            allowFileAccess = true
                            allowContentAccess = true
                            mixedContentMode = WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
                            mediaPlaybackRequiresUserGesture = false
                            useWideViewPort = true
                            loadWithOverviewMode = true
                            // Lets the page offer this app's Reload and Switch PC in its settings.
                            userAgentString = "$userAgentString AutomataApp/1"
                        }
                        // Android offers this object to every frame, the sandboxed pictures and demos in
                        // replies included, so each call must carry a key only the app's own scripts know.
                        addJavascriptInterface(bridge, "AutomataAndroid")
                        bridge.view = this
                        webChromeClient = object : WebChromeClient() {
                            override fun onProgressChanged(view: WebView?, newProgress: Int) {
                                progress = newProgress / 100f
                                loading = newProgress < 100
                            }

                            override fun onShowFileChooser(
                                webView: WebView?,
                                filePathCallback: ValueCallback<Array<Uri>>?,
                                fileChooserParams: FileChooserParams?,
                            ): Boolean {
                                pendingFileUpload?.onReceiveValue(null)
                                pendingFileUpload = filePathCallback
                                filePicker.launch(arrayOf("*/*"))
                                return true
                            }
                        }
                        webViewClient = object : WebViewClient() {
                            override fun shouldOverrideUrlLoading(
                                view: WebView?,
                                request: WebResourceRequest?,
                            ): Boolean {
                                val target = request?.url ?: return false
                                // Reload and Switch PC, offered by the page in Settings → Phone access.
                                if (target.scheme == "automata-app") {
                                    if (request.isForMainFrame) when (target.host) {
                                        "reload" -> view?.reload()
                                        "switch" -> onSwitchPc()
                                    }
                                    return true
                                }
                                val baseHost = runCatching { URI.create(config.baseUrl).host }.getOrNull()
                                if (target.host != null && baseHost != null &&
                                    !target.host.equals(baseHost, ignoreCase = true)
                                ) {
                                    runCatching {
                                        ctx.startActivity(Intent(Intent.ACTION_VIEW, target))
                                    }
                                    return true
                                }
                                return false
                            }

                            override fun onPageStarted(
                                view: WebView?,
                                url: String?,
                                favicon: android.graphics.Bitmap?,
                            ) {
                                loading = true
                                mainFrameError = null
                            }

                            override fun onPageFinished(view: WebView?, url: String?) {
                                loading = false
                                CookieManager.getInstance().flush()
                                view?.evaluateJavascript(bridge.pageScript(), null)
                            }

                            override fun onReceivedHttpError(
                                view: WebView?,
                                request: WebResourceRequest?,
                                errorResponse: WebResourceResponse?,
                            ) {
                                if (request?.isForMainFrame == true && errorResponse?.statusCode == 401 &&
                                    config.pairCode.isNotBlank() && !repaired
                                ) {
                                    repaired = true
                                    view?.post { view.loadUrl(config.pairUrl) }
                                }
                            }

                            override fun onReceivedError(
                                view: WebView?,
                                request: WebResourceRequest?,
                                error: WebResourceError?,
                            ) {
                                if (request?.isForMainFrame == true) {
                                    loading = false
                                    mainFrameError = error?.description?.toString()
                                        ?: "Unable to reach ${config.hostLabel}."
                                }
                            }
                        }
                        setDownloadListener { url, userAgent, contentDisposition, mimeType, _ ->
                            handleDownload(
                                context = ctx,
                                webView = this,
                                bridge = bridge,
                                url = url,
                                userAgent = userAgent,
                                contentDisposition = contentDisposition,
                                mimeType = mimeType,
                            )
                        }
                        webViewRef = this
                        loadUrl(startUrl)
                    }
                },
                update = { view ->
                    webViewRef = view
                    view.setBackgroundColor(k.paper.toArgb())
                },
            )

            if (loading && progress < 1f) {
                Box(
                    Modifier
                        .align(Alignment.TopStart)
                        .fillMaxWidth(progress.coerceIn(0.05f, 1f))
                        .height(2.dp)
                        .background(k.ink),
                )
            }

            if (mainFrameError != null) {
                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .paperGrid()
                        .padding(28.dp),
                    verticalArrangement = Arrangement.Center,
                ) {
                    Eyebrow("Connection", color = k.danger)
                    Spacer(Modifier.height(8.dp))
                    Text(
                        text = "The PC isn't answering",
                        color = k.ink,
                        fontFamily = Cormorant,
                        fontWeight = FontWeight.Medium,
                        fontSize = 34.sp,
                        lineHeight = 36.sp,
                    )
                    Spacer(Modifier.height(10.dp))
                    Text(
                        text = mainFrameError!!,
                        color = k.muted,
                        fontFamily = Plex,
                        fontSize = 12.sp,
                        lineHeight = 18.sp,
                    )
                    Spacer(Modifier.height(10.dp))
                    Text(
                        text = "Check that Automata is running on the PC with Settings → Phone access on, " +
                            "and that both devices share Wi-Fi or Tailscale.",
                        color = k.ink,
                        fontSize = 15.sp,
                        lineHeight = 22.sp,
                    )
                    Spacer(Modifier.height(24.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        HotButton(
                            text = "Retry",
                            onClick = {
                                mainFrameError = null
                                if (onRetry != null) onRetry() else webViewRef?.loadUrl(startUrl)
                            },
                            modifier = Modifier.weight(1f),
                        )
                        PlainButton("Switch PC", onClick = onSwitchPc, modifier = Modifier.weight(1f))
                    }
                }
            }
        }
    }
}

/**
 * What the web page may ask of the app: save a download, report the theme picked in Automata's
 * settings, and the small vibration of a pressed button. Every call carries [key], which only the scripts this app injects into the main frame
 * know, so code in other frames can't use it.
 */
private class AppBridge(private val context: Context) {
    val key: String = UUID.randomUUID().toString()
    private val main = android.os.Handler(context.mainLooper)
    var view: View? = null

    @JavascriptInterface
    fun saveFile(key: String, dataUrl: String, filename: String, mimeType: String) {
        if (key != this.key) return
        val comma = dataUrl.indexOf(',')
        if (comma < 0) return
        val bytes = Base64.decode(dataUrl.substring(comma + 1), Base64.DEFAULT)
        val safeName = filename.ifBlank { "automata-download" }.replace(Regex("[/\\\\]"), "_")
        val resolvedMime = mimeType.ifBlank { "application/octet-stream" }
        saveBytesToDownloads(context, safeName, resolvedMime, bytes)
        main.post {
            Toast.makeText(context, "Saved $safeName to Downloads", Toast.LENGTH_SHORT).show()
        }
    }

    @JavascriptInterface
    fun theme(key: String, paper: String, ink: String, accent: String, second: String) {
        if (key != this.key) return
        val palette = AutomataPalette.fromHex(paper, ink, accent, second) ?: return
        main.post { ThemeStore.save(context, palette) }
    }

    /** Follows the phone's own touch feedback setting. */
    @JavascriptInterface
    fun tap(key: String) {
        if (key != this.key) return
        main.post { view?.performHapticFeedback(HapticFeedbackConstants.CONTEXT_CLICK) }
    }

    /** Reports the page's theme now and whenever the settings change it, and presses of its main buttons. */
    fun pageScript(): String = """
        (() => {
          const key = ${JSONObject.quote(key)};
          const root = document.documentElement;
          const send = () => {
            const s = getComputedStyle(root);
            AutomataAndroid.theme(key, ...['--paper', '--ink', '--acid', '--violet'].map(v => s.getPropertyValue(v).trim()));
          };
          send();
          if (!window.__automataThemeWatch) {
            window.__automataThemeWatch = new MutationObserver(send);
            window.__automataThemeWatch.observe(root, {attributes: true, attributeFilter: ['style', 'data-tone']});
            const felt = '.send,.plus-btn,.phone-tools button,#choose,.sidebar button,.phone-rows button,.quick-acts button,.seg button,.msg-more,input[type=checkbox]';
            document.addEventListener('click', ev => { if (ev.isTrusted && ev.target.closest(felt)) AutomataAndroid.tap(key); }, true);
          }
        })();
    """.trimIndent()
}

private fun saveBytesToDownloads(
    context: Context,
    filename: String,
    mimeType: String,
    bytes: ByteArray,
) {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
        val values = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, filename)
            put(MediaStore.Downloads.MIME_TYPE, mimeType)
            put(MediaStore.Downloads.IS_PENDING, 1)
        }
        val resolver = context.contentResolver
        val uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: return
        resolver.openOutputStream(uri)?.use { it.write(bytes) }
        values.clear()
        values.put(MediaStore.Downloads.IS_PENDING, 0)
        resolver.update(uri, values, null, null)
    } else {
        @Suppress("DEPRECATION")
        val dir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS)
        dir.mkdirs()
        FileOutputStream(File(dir, filename)).use { it.write(bytes) }
    }
}

private fun handleDownload(
    context: Context,
    webView: WebView,
    bridge: AppBridge,
    url: String,
    userAgent: String,
    contentDisposition: String,
    mimeType: String,
) {
    val filename = URLUtil.guessFileName(url, contentDisposition, mimeType)
    if (url.startsWith("blob:") || url.startsWith("data:")) {
        val jsUrl = JSONObject.quote(url)
        val jsName = JSONObject.quote(filename)
        val jsMime = JSONObject.quote(mimeType)
        val jsKey = JSONObject.quote(bridge.key)
        webView.evaluateJavascript(
            """
            (async () => {
              const res = await fetch($jsUrl);
              const blob = await res.blob();
              const reader = new FileReader();
              reader.onloadend = () => {
                if (typeof reader.result === 'string') {
                  AutomataAndroid.saveFile($jsKey, reader.result, $jsName, blob.type || $jsMime);
                }
              };
              reader.readAsDataURL(blob);
            })();
            """.trimIndent(),
            null,
        )
        return
    }
    runCatching {
        val request = DownloadManager.Request(Uri.parse(url)).apply {
            setMimeType(mimeType)
            val cookies = CookieManager.getInstance().getCookie(url)
            if (!cookies.isNullOrBlank()) addRequestHeader("Cookie", cookies)
            addRequestHeader("User-Agent", userAgent)
            setTitle(filename)
            setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
            setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, filename)
        }
        val dm = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        dm.enqueue(request)
        Toast.makeText(context, "Downloading $filename…", Toast.LENGTH_SHORT).show()
    }.onFailure {
        Toast.makeText(context, "Download failed: ${it.message}", Toast.LENGTH_SHORT).show()
    }
}
