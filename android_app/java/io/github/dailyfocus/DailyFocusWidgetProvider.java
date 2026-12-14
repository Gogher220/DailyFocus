package io.github.dailyfocus;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.os.SystemClock;
import android.widget.RemoteViews;

public class DailyFocusWidgetProvider extends AppWidgetProvider {
    public static final String ACTION_REFRESH = "io.github.dailyfocus.ACTION_REFRESH_WIDGET";
    public static final String ACTION_TICK = "io.github.dailyfocus.ACTION_TICK_WIDGET";

    @Override
    public void onUpdate(Context context, AppWidgetManager appWidgetManager, int[] appWidgetIds) {
        updateAllWidgets(context);
        scheduleMinuteTick(context);
    }

    @Override
    public void onEnabled(Context context) {
        super.onEnabled(context);
        updateAllWidgets(context);
        scheduleMinuteTick(context);
    }

    @Override
    public void onDisabled(Context context) {
        super.onDisabled(context);
        cancelMinuteTick(context);
    }

    @Override
    public void onReceive(final Context context, Intent intent) {
        super.onReceive(context, intent);
        String action = intent != null ? intent.getAction() : "";
        if (ACTION_REFRESH.equals(action)) {
            final PendingResult pr = goAsync();
            new Thread(new Runnable() {
                @Override
                public void run() {
                    try {
                        ScheduleEngine.trySilentRemotePull(context);
                        updateAllWidgets(context);
                        FloatingPinService.requestRefresh(context);
                    } finally {
                        pr.finish();
                    }
                }
            }).start();
        } else if (ACTION_TICK.equals(action)
                || Intent.ACTION_BOOT_COMPLETED.equals(action)
                || Intent.ACTION_TIME_CHANGED.equals(action)
                || Intent.ACTION_DATE_CHANGED.equals(action)) {
            updateAllWidgets(context);
            FloatingPinService.requestRefresh(context);
            scheduleMinuteTick(context);
        }
    }

    public static void updateAllWidgets(Context context) {
        AppWidgetManager mgr = AppWidgetManager.getInstance(context);
        ComponentName cn = new ComponentName(context, DailyFocusWidgetProvider.class);
        int[] ids = mgr.getAppWidgetIds(cn);
        if (ids == null || ids.length == 0) return;

        ScheduleEngine.Snapshot s = ScheduleEngine.computeSnapshot(context);
        for (int appWidgetId : ids) {
            RemoteViews rv = new RemoteViews(context.getPackageName(), R.layout.widget_daily_focus);
            rv.setTextViewText(R.id.w_date, s.dateHeader);
            rv.setTextViewText(R.id.w_prog_pill, s.progressPill);
            rv.setTextViewText(R.id.w_now_tag, s.nowTag);
            rv.setTextColor(R.id.w_now_tag, s.nowColor);
            rv.setTextViewText(R.id.w_now_end, s.nowEnd);
            rv.setTextViewText(R.id.w_now_title, s.nowTitle);
            rv.setProgressBar(R.id.w_now_bar, 100, s.nowProgress, false);
            rv.setTextViewText(R.id.w_next_span, s.nextSpan);
            rv.setTextViewText(R.id.w_next_title, s.nextTitle);
            if (s.quoteLine != null && !s.quoteLine.isEmpty()) {
                rv.setTextViewText(R.id.w_quote, s.quoteLine);
            }

            Intent openIntent = new Intent(context, MainActivity.class);
            openIntent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            PendingIntent openPi = PendingIntent.getActivity(
                    context, 100, openIntent, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            rv.setOnClickPendingIntent(R.id.widget_root, openPi);

            Intent refIntent = new Intent(context, DailyFocusWidgetProvider.class);
            refIntent.setAction(ACTION_REFRESH);
            PendingIntent refPi = PendingIntent.getBroadcast(
                    context, 101, refIntent, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            rv.setOnClickPendingIntent(R.id.w_btn_refresh, refPi);

            mgr.updateAppWidget(appWidgetId, rv);
        }
    }

    public static void scheduleMinuteTick(Context context) {
        AppWidgetManager mgr = AppWidgetManager.getInstance(context);
        int[] ids = mgr.getAppWidgetIds(new ComponentName(context, DailyFocusWidgetProvider.class));
        if (ids == null || ids.length == 0) return;

        AlarmManager am = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        Intent i = new Intent(context, DailyFocusWidgetProvider.class);
        i.setAction(ACTION_TICK);
        PendingIntent pi = PendingIntent.getBroadcast(
                context, 102, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        am.set(AlarmManager.ELAPSED_REALTIME, SystemClock.elapsedRealtime() + 60000L, pi);
    }

    public static void cancelMinuteTick(Context context) {
        AlarmManager am = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        Intent i = new Intent(context, DailyFocusWidgetProvider.class);
        i.setAction(ACTION_TICK);
        PendingIntent pi = PendingIntent.getBroadcast(
                context, 102, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        am.cancel(pi);
    }
}
