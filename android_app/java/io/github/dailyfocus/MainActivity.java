package io.github.dailyfocus;

import android.Manifest;
import android.app.Activity;
import android.appwidget.AppWidgetManager;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.view.Window;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

public class MainActivity extends Activity {
    private WebView webView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        Window w = getWindow();
        if (w != null) {
            w.setStatusBarColor(Color.parseColor("#111318"));
            w.setNavigationBarColor(Color.parseColor("#111318"));
        }

        webView = new WebView(this);
        webView.setBackgroundColor(Color.parseColor("#111318"));
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setAllowFileAccess(true);
        ws.setTextZoom(100);
        ws.setCacheMode(WebSettings.LOAD_NO_CACHE);

        webView.setWebViewClient(new WebViewClient());
        webView.setWebChromeClient(new WebChromeClient());
        webView.addJavascriptInterface(new AndroidBridge(this), "AndroidBridge");

        setContentView(webView);
        webView.loadUrl("file:///android_asset/index.html");
        DailyFocusWidgetProvider.updateAllWidgets(this);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (webView != null) {
            webView.evaluateJavascript("if(window.onNativeResume)window.onNativeResume();", null);
        }
        DailyFocusWidgetProvider.updateAllWidgets(this);
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    private void ensureNotificationPermissionIfNeeded() {
        if (Build.VERSION.SDK_INT >= 33) {
            if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 301);
            }
        }
    }

    public final class AndroidBridge {
        private final Context ctx;

        AndroidBridge(Context ctx) {
            this.ctx = ctx.getApplicationContext();
        }

        @JavascriptInterface
        public String getStoredBundle() {
            return ScheduleEngine.loadBundleString(ctx);
        }

        @JavascriptInterface
        public void saveSyncBundle(String json) {
            ScheduleEngine.saveBundleString(ctx, json);
            DailyFocusWidgetProvider.updateAllWidgets(ctx);
            FloatingPinService.requestRefresh(ctx);
        }

        @JavascriptInterface
        public String httpFetch(String url, String method, String headersJson, String body) {
            return ScheduleEngine.httpFetchJsonResult(url, method, headersJson, body);
        }

        @JavascriptInterface
        public void refreshWidgets() {
            DailyFocusWidgetProvider.updateAllWidgets(ctx);
            FloatingPinService.requestRefresh(ctx);
        }

        @JavascriptInterface
        public boolean isFloatingPinActive() {
            return FloatingPinService.isFloatOn(ctx);
        }

        @JavascriptInterface
        public boolean isNotifPinActive() {
            return FloatingPinService.isNotifOn(ctx);
        }

        @JavascriptInterface
        public String toggleFloatingPin() {
            if (!Settings.canDrawOverlays(ctx)) {
                Intent intent = new Intent(
                        Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                        Uri.parse("package:" + ctx.getPackageName()));
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                ctx.startActivity(intent);
                return "NEED_PERMISSION";
            }
            ensureNotificationPermissionIfNeeded();
            boolean next = !FloatingPinService.isFloatOn(ctx);
            FloatingPinService.setModes(ctx, next, FloatingPinService.isNotifOn(ctx));
            return next ? "ON" : "OFF";
        }

        @JavascriptInterface
        public String toggleNotifPin() {
            ensureNotificationPermissionIfNeeded();
            boolean next = !FloatingPinService.isNotifOn(ctx);
            FloatingPinService.setModes(ctx, FloatingPinService.isFloatOn(ctx), next);
            return next ? "ON" : "OFF";
        }

        @JavascriptInterface
        public boolean requestPinHomeWidget() {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                AppWidgetManager mgr = AppWidgetManager.getInstance(ctx);
                ComponentName provider = new ComponentName(ctx, DailyFocusWidgetProvider.class);
                if (mgr != null && mgr.isRequestPinAppWidgetSupported()) {
                    return mgr.requestPinAppWidget(provider, null, null);
                }
            }
            return false;
        }

        @JavascriptInterface
        public void copyText(String text) {
            ClipboardManager cm = (ClipboardManager) ctx.getSystemService(Context.CLIPBOARD_SERVICE);
            if (cm != null && text != null) {
                cm.setPrimaryClip(ClipData.newPlainText("DailyFocus Quote", text));
            }
        }
    }
}
