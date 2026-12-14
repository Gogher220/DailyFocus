package io.github.dailyfocus;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.provider.Settings;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.TextView;

public class FloatingPinService extends Service {
    public static final String PREFS = "df_open_pin_prefs";
    public static final String KEY_FLOAT_ON = "float_on";
    public static final String KEY_NOTIF_ON = "notif_on";
    public static final String ACTION_SYNC_STATE = "io.github.dailyfocus.ACTION_SYNC_PIN_STATE";

    private static final String CHANNEL_ID = "dailyfocus_pin_channel";
    private static final int NOTIF_ID = 2027;

    private WindowManager wm;
    private View floatRoot;
    private WindowManager.LayoutParams lp;
    private boolean expanded = false;

    private TextView tvCompactMain;
    private TextView tvCompactEnd;
    private LinearLayout boxExpanded;
    private TextView tvExpNowTag;
    private TextView tvExpNowTitle;
    private TextView tvExpNext;
    private TextView tvExpQuote;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable tickRunnable = new Runnable() {
        @Override
        public void run() {
            refreshUiAndNotification();
            handler.postDelayed(this, 15000L);
        }
    };

    public static boolean isFloatOn(Context ctx) {
        SharedPreferences sp = ctx.getSharedPreferences(PREFS, MODE_PRIVATE);
        return sp.getBoolean(KEY_FLOAT_ON, false) && Settings.canDrawOverlays(ctx);
    }

    public static boolean isNotifOn(Context ctx) {
        SharedPreferences sp = ctx.getSharedPreferences(PREFS, MODE_PRIVATE);
        return sp.getBoolean(KEY_NOTIF_ON, false);
    }

    public static void setModes(Context ctx, boolean floatOn, boolean notifOn) {
        ctx.getSharedPreferences(PREFS, MODE_PRIVATE)
                .edit()
                .putBoolean(KEY_FLOAT_ON, floatOn)
                .putBoolean(KEY_NOTIF_ON, notifOn)
                .apply();
        Intent i = new Intent(ctx, FloatingPinService.class);
        i.setAction(ACTION_SYNC_STATE);
        if (floatOn || notifOn) {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                ctx.startForegroundService(i);
            } else {
                ctx.startService(i);
            }
        } else {
            ctx.stopService(i);
        }
    }

    public static void requestRefresh(Context ctx) {
        if (isFloatOn(ctx) || isNotifOn(ctx)) {
            Intent i = new Intent(ctx, FloatingPinService.class);
            i.setAction(ACTION_SYNC_STATE);
            try {
                ctx.startService(i);
            } catch (Exception ignored) {
            }
        }
    }

    @Override
    public void onCreate() {
        super.onCreate();
        wm = (WindowManager) getSystemService(WINDOW_SERVICE);
        ensureChannel();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        boolean wantFloat = isFloatOn(this);
        boolean wantNotif = isNotifOn(this);

        if (!wantFloat && !wantNotif) {
            removeFloatingView();
            stopForeground(true);
            stopSelf();
            return START_NOT_STICKY;
        }

        Notification notif = buildPinnedNotification(ScheduleEngine.computeSnapshot(this));
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(NOTIF_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        } else {
            startForeground(NOTIF_ID, notif);
        }

        if (wantFloat) {
            ensureFloatingView();
        } else {
            removeFloatingView();
        }

        handler.removeCallbacks(tickRunnable);
        handler.post(tickRunnable);
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        handler.removeCallbacks(tickRunnable);
        removeFloatingView();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private int dp(int v) {
        return (int) TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics());
    }

    private void ensureChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel ch = new NotificationChannel(
                    CHANNEL_ID,
                    "DailyFocus 实时置顶计划",
                    NotificationManager.IMPORTANCE_LOW);
            ch.setDescription("在锁屏与通知栏顶部常驻显示此刻事项、下一件事与每日励志语录");
            ch.setShowBadge(false);
            NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
            if (nm != null) nm.createNotificationChannel(ch);
        }
    }

    private Notification buildPinnedNotification(ScheduleEngine.Snapshot s) {
        Intent open = new Intent(this, MainActivity.class);
        open.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent pi = PendingIntent.getActivity(
                this, 200, open, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

        String title = s.nowTitle + " (" + s.nowEnd + ")";
        String big = s.nextSpan + "  " + s.nextTitle
                + (s.quoteLine.isEmpty() ? "" : ("\n" + s.quoteLine));

        Notification.Builder b = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                ? new Notification.Builder(this, CHANNEL_ID)
                : new Notification.Builder(this);

        b.setSmallIcon(R.drawable.ic_launcher)
                .setContentTitle(title)
                .setContentText(s.nextSpan + " " + s.nextTitle)
                .setStyle(new Notification.BigTextStyle().bigText(big))
                .setContentIntent(pi)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setVisibility(Notification.VISIBILITY_PUBLIC);
        return b.build();
    }

    private void ensureFloatingView() {
        if (floatRoot != null || wm == null || !Settings.canDrawOverlays(this)) return;

        final SharedPreferences sp = getSharedPreferences(PREFS, MODE_PRIVATE);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(Color.parseColor("#EE16181D"));
        bg.setCornerRadius(dp(14));
        bg.setStroke(dp(1), Color.parseColor("#3E485C"));
        root.setBackground(bg);
        root.setPadding(dp(11), dp(8), dp(11), dp(8));

        LinearLayout topRow = new LinearLayout(this);
        topRow.setOrientation(LinearLayout.HORIZONTAL);
        topRow.setGravity(Gravity.CENTER_VERTICAL);

        tvCompactMain = new TextView(this);
        tvCompactMain.setTextColor(Color.parseColor("#F5F8FD"));
        tvCompactMain.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.2f);
        tvCompactMain.setTypeface(Typeface.DEFAULT_BOLD);
        tvCompactMain.setSingleLine(true);
        tvCompactMain.setEllipsize(TextUtils.TruncateAt.END);
        tvCompactMain.setMaxWidth(dp(185));
        topRow.addView(tvCompactMain);

        tvCompactEnd = new TextView(this);
        tvCompactEnd.setTextColor(Color.parseColor("#8EF0C4"));
        tvCompactEnd.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f);
        tvCompactEnd.setTypeface(Typeface.DEFAULT_BOLD);
        tvCompactEnd.setPadding(dp(7), 0, dp(4), 0);
        topRow.addView(tvCompactEnd);

        TextView btnClose = new TextView(this);
        btnClose.setText("×");
        btnClose.setTextColor(Color.parseColor("#8E98AD"));
        btnClose.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f);
        btnClose.setPadding(dp(5), 0, dp(2), 0);
        btnClose.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                setModes(FloatingPinService.this, false, isNotifOn(FloatingPinService.this));
            }
        });
        topRow.addView(btnClose);
        root.addView(topRow);

        boxExpanded = new LinearLayout(this);
        boxExpanded.setOrientation(LinearLayout.VERTICAL);
        boxExpanded.setPadding(0, dp(6), 0, dp(2));
        boxExpanded.setVisibility(expanded ? View.VISIBLE : View.GONE);

        tvExpNowTag = new TextView(this);
        tvExpNowTag.setTextSize(TypedValue.COMPLEX_UNIT_SP, 10.5f);
        tvExpNowTag.setTextColor(Color.parseColor("#8EF0C4"));
        boxExpanded.addView(tvExpNowTag);

        tvExpNowTitle = new TextView(this);
        tvExpNowTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f);
        tvExpNowTitle.setTypeface(Typeface.DEFAULT_BOLD);
        tvExpNowTitle.setTextColor(Color.WHITE);
        tvExpNowTitle.setPadding(0, dp(2), 0, dp(5));
        boxExpanded.addView(tvExpNowTitle);

        tvExpNext = new TextView(this);
        tvExpNext.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.2f);
        tvExpNext.setTextColor(Color.parseColor("#C7D2E6"));
        tvExpNext.setPadding(0, 0, 0, dp(5));
        boxExpanded.addView(tvExpNext);

        tvExpQuote = new TextView(this);
        tvExpQuote.setTextSize(TypedValue.COMPLEX_UNIT_SP, 10.5f);
        tvExpQuote.setTextColor(Color.parseColor("#E0AA74"));
        tvExpQuote.setMaxLines(2);
        tvExpQuote.setEllipsize(TextUtils.TruncateAt.END);
        boxExpanded.addView(tvExpQuote);

        TextView btnOpenApp = new TextView(this);
        btnOpenApp.setText("↗ 打开完整日程面板");
        btnOpenApp.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f);
        btnOpenApp.setTypeface(Typeface.DEFAULT_BOLD);
        btnOpenApp.setTextColor(Color.parseColor("#8EF0C4"));
        btnOpenApp.setPadding(0, dp(6), 0, dp(2));
        btnOpenApp.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                Intent open = new Intent(FloatingPinService.this, MainActivity.class);
                open.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
                startActivity(open);
            }
        });
        boxExpanded.addView(btnOpenApp);
        root.addView(boxExpanded);

        lp = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                PixelFormat.TRANSLUCENT);
        lp.gravity = Gravity.TOP | Gravity.START;
        lp.x = sp.getInt("float_x", dp(14));
        lp.y = sp.getInt("float_y", dp(96));

        root.setOnTouchListener(new View.OnTouchListener() {
            private int initX, initY;
            private float touchX, touchY;
            private boolean dragged;

            @Override
            public boolean onTouch(View v, MotionEvent ev) {
                switch (ev.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN:
                        initX = lp.x;
                        initY = lp.y;
                        touchX = ev.getRawX();
                        touchY = ev.getRawY();
                        dragged = false;
                        return true;
                    case MotionEvent.ACTION_MOVE:
                        int dx = (int) (ev.getRawX() - touchX);
                        int dy = (int) (ev.getRawY() - touchY);
                        if (Math.abs(dx) > dp(6) || Math.abs(dy) > dp(6)) {
                            dragged = true;
                        }
                        if (dragged && floatRoot != null) {
                            lp.x = initX + dx;
                            lp.y = initY + dy;
                            wm.updateViewLayout(floatRoot, lp);
                        }
                        return true;
                    case MotionEvent.ACTION_UP:
                        if (!dragged) {
                            expanded = !expanded;
                            if (boxExpanded != null) {
                                boxExpanded.setVisibility(expanded ? View.VISIBLE : View.GONE);
                            }
                        } else {
                            sp.edit().putInt("float_x", lp.x).putInt("float_y", lp.y).apply();
                        }
                        return true;
                }
                return false;
            }
        });

        wm.addView(root, lp);
        floatRoot = root;
    }

    private void removeFloatingView() {
        if (floatRoot != null && wm != null) {
            try {
                wm.removeView(floatRoot);
            } catch (Exception ignored) {
            }
            floatRoot = null;
        }
    }

    private void refreshUiAndNotification() {
        ScheduleEngine.Snapshot s = ScheduleEngine.computeSnapshot(this);
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        if (nm != null) {
            nm.notify(NOTIF_ID, buildPinnedNotification(s));
        }

        if (floatRoot != null) {
            String shortTitle = s.nowTitle.length() > 14 ? s.nowTitle.substring(0, 14) + "…" : s.nowTitle;
            tvCompactMain.setText("📌 " + shortTitle);
            tvCompactEnd.setText(s.nowEnd);
            tvCompactEnd.setTextColor(s.nowColor);

            tvExpNowTag.setText(s.dateHeader + " · " + s.progressPill + "  |  " + s.nowTag);
            tvExpNowTag.setTextColor(s.nowColor);
            tvExpNowTitle.setText(s.nowTitle);
            tvExpNext.setText(s.nextSpan + " · " + s.nextTitle);
            tvExpQuote.setText(s.quoteLine);
        }
    }
}
