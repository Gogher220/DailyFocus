package io.github.dailyfocus;

import android.content.Context;
import android.graphics.Color;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.Iterator;
import java.util.List;
import java.util.Set;

public final class ScheduleEngine {
    public static final LocalDate QUOTE_ANCHOR = LocalDate.of(2026, 12, 14);
    private static final String BUNDLE_FILE = "sync_bundle.json";

    public static final class Snapshot {
        public String dateHeader = "";
        public String progressPill = "今日 0/0";
        public String nowTag = "● 此刻进行中";
        public String nowEnd = "至 --:--";
        public String nowTitle = "暂无日程";
        public int nowProgress = 0;
        public int nowColor = Color.parseColor("#4FA882");
        public String nextSpan = "▸ 下一件";
        public String nextTitle = "暂无后续日程";
        public String quoteLine = "";
        public String quoteZh = "";
        public String quoteAuthor = "";
    }

    private static final class TimedEv {
        String id;
        String title;
        String category;
        String source;
        int color;
        ZonedDateTime start;
        ZonedDateTime end;
    }

    public static String readStream(InputStream is) throws Exception {
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        byte[] buf = new byte[4096];
        int n;
        while ((n = is.read(buf)) != -1) {
            bos.write(buf, 0, n);
        }
        return new String(bos.toByteArray(), StandardCharsets.UTF_8);
    }

    public static synchronized String loadBundleString(Context ctx) {
        File f = new File(ctx.getFilesDir(), BUNDLE_FILE);
        if (f.exists() && f.length() > 10) {
            try (FileInputStream fis = new FileInputStream(f)) {
                return readStream(fis);
            } catch (Exception ignored) {
            }
        }
        try (InputStream is = ctx.getAssets().open("seed_bundle.json")) {
            return readStream(is);
        } catch (Exception e) {
            return "{}";
        }
    }

    public static synchronized void saveBundleString(Context ctx, String json) {
        if (json == null || json.length() < 10) return;
        File f = new File(ctx.getFilesDir(), BUNDLE_FILE);
        try (FileOutputStream fos = new FileOutputStream(f, false)) {
            fos.write(json.getBytes(StandardCharsets.UTF_8));
            fos.flush();
        } catch (Exception ignored) {
        }
    }

    public static String httpFetchJsonResult(String urlStr, String method, String headersJson, String body) {
        JSONObject res = new JSONObject();
        HttpURLConnection conn = null;
        try {
            URL url = new URL(urlStr);
            conn = (HttpURLConnection) url.openConnection();
            conn.setRequestMethod(method == null || method.isEmpty() ? "GET" : method);
            conn.setConnectTimeout(7000);
            conn.setReadTimeout(9000);
            conn.setUseCaches(false);
            conn.setRequestProperty("Accept", "application/json");
            if (headersJson != null && headersJson.length() > 2) {
                JSONObject hdrs = new JSONObject(headersJson);
                Iterator<String> keys = hdrs.keys();
                while (keys.hasNext()) {
                    String k = keys.next();
                    conn.setRequestProperty(k, hdrs.optString(k, ""));
                }
            }
            if ("POST".equalsIgnoreCase(method) && body != null) {
                if (conn.getRequestProperty("Content-Type") == null) {
                    conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                }
                conn.setDoOutput(true);
                byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
                try (OutputStream os = conn.getOutputStream()) {
                    os.write(bytes);
                }
            }
            int code = conn.getResponseCode();
            InputStream stream = (code >= 200 && code < 400) ? conn.getInputStream() : conn.getErrorStream();
            String respBody = stream != null ? readStream(stream) : "";
            res.put("ok", code >= 200 && code < 300);
            res.put("status", code);
            res.put("body", respBody);
        } catch (Exception e) {
            try {
                res.put("ok", false);
                res.put("status", 0);
                res.put("error", e.getMessage() != null ? e.getMessage() : e.getClass().getSimpleName());
            } catch (Exception ignored) {
            }
        } finally {
            if (conn != null) conn.disconnect();
        }
        return res.toString();
    }

    public static void trySilentRemotePull(Context ctx) {
        try {
            JSONObject cur = new JSONObject(loadBundleString(ctx));
            String pcUrl = cur.optString("pc_url", "").trim();
            String cloudUrl = cur.optString("cloud_url", "").trim();
            String respJson = null;

            if (!pcUrl.isEmpty()) {
                String target = pcUrl.endsWith("/") ? (pcUrl + "api/sync") : (pcUrl + "/api/sync");
                JSONObject post = new JSONObject();
                post.put("done_ids", cur.optJSONArray("done_ids") != null ? cur.optJSONArray("done_ids") : new JSONArray());
                respJson = httpFetchJsonResult(target, "POST", "{}", post.toString());
            } else if (!cloudUrl.isEmpty()) {
                String sep = cloudUrl.contains("?") ? "&" : "?";
                respJson = httpFetchJsonResult(cloudUrl + sep + "t=" + System.currentTimeMillis(), "GET", "{}", "");
            }

            if (respJson != null) {
                JSONObject wrapper = new JSONObject(respJson);
                if (wrapper.optBoolean("ok", false)) {
                    JSONObject remote = new JSONObject(wrapper.optString("body", "{}"));
                    if (remote.has("schedule")) {
                        cur.put("schedule", remote.getJSONObject("schedule"));
                        if (remote.has("quotes")) cur.put("quotes", remote.getJSONArray("quotes"));
                        if (remote.has("done_ids")) cur.put("done_ids", remote.getJSONArray("done_ids"));
                        if (remote.has("custom_events")) cur.put("custom_events", remote.getJSONArray("custom_events"));
                        if (remote.has("quote_offset")) {
                            cur.put("quote_offset", remote.optInt("quote_offset", 0));
                            cur.put("quote_offset_date", remote.optString("today", LocalDate.now().toString()));
                        }
                        saveBundleString(ctx, cur.toString());
                    }
                }
            }
        } catch (Exception ignored) {
        }
    }

    private static int safeColor(String hex, String fallback) {
        try {
            if (hex != null && hex.startsWith("#")) return Color.parseColor(hex);
        } catch (Exception ignored) {
        }
        return Color.parseColor(fallback);
    }

    private static String fmtHM(ZonedDateTime dt, ZonedDateTime refStart) {
        if (dt.getHour() == 0 && dt.getMinute() == 0 && (refStart == null || dt.isAfter(refStart))) {
            return "24:00";
        }
        return String.format("%02d:%02d", dt.getHour(), dt.getMinute());
    }

    private static String fmtBriefRem(long seconds) {
        long m = Math.max(0, (seconds + 30) / 60);
        long h = m / 60;
        long rm = m % 60;
        if (h > 0) return h + "h" + (rm > 0 ? rm + "m" : "");
        return Math.max(1, rm) + "分";
    }

    public static Snapshot computeSnapshot(Context ctx) {
        Snapshot snap = new Snapshot();
        ZoneId zone = ZoneId.systemDefault();
        ZonedDateTime now = ZonedDateTime.now(zone);
        LocalDate today = now.toLocalDate();
        String[] wds = {"周一", "周二", "周三", "周四", "周五", "周六", "周日"};
        String wd = wds[today.getDayOfWeek().getValue() - 1];
        snap.dateHeader = today.getMonthValue() + "月" + today.getDayOfMonth() + "日 " + wd;

        try {
            JSONObject bundle = new JSONObject(loadBundleString(ctx));

            JSONArray quotes = bundle.optJSONArray("quotes");
            if (quotes != null && quotes.length() > 0) {
                String offDate = bundle.optString("quote_offset_date", "");
                int off = today.toString().equals(offDate) ? bundle.optInt("quote_offset", 0) : 0;
                long delta = ChronoUnit.DAYS.between(QUOTE_ANCHOR, today);
                int idx = Math.floorMod((int) delta + off, quotes.length());
                JSONObject q = quotes.getJSONObject(idx);
                String zh = q.optString("zh", "");
                String authorRaw = q.optString("author", "");
                int p = authorRaw.indexOf('(');
                String shortAuthor = (p > 0 ? authorRaw.substring(0, p) : authorRaw).trim();
                snap.quoteZh = zh;
                snap.quoteAuthor = shortAuthor;
                snap.quoteLine = "✦ “" + zh + "” — " + shortAuthor;
            }

            Set<String> doneSet = new HashSet<>();
            JSONArray doneArr = bundle.optJSONArray("done_ids");
            if (doneArr != null) {
                for (int i = 0; i < doneArr.length(); i++) doneSet.add(doneArr.optString(i, ""));
            }

            List<TimedEv> all = new ArrayList<>();
            JSONObject sched = bundle.optJSONObject("schedule");
            boolean isDemo = sched != null && sched.optBoolean("is_demo", false);
            long demoShiftDays = 0;
            if (isDemo) {
                try {
                    LocalDate anchor = LocalDate.parse(sched.optString("demo_anchor_date", "2026-12-14").substring(0, 10));
                    demoShiftDays = ChronoUnit.DAYS.between(anchor, today);
                } catch (Exception ignored) {
                }
            }

            JSONArray baseEvs = sched != null ? sched.optJSONArray("events") : null;
            JSONArray customEvs = bundle.optJSONArray("custom_events");

            for (int sIdx = 0; sIdx < 2; sIdx++) {
                JSONArray arr = (sIdx == 0) ? baseEvs : customEvs;
                long shift = (sIdx == 0 && isDemo) ? demoShiftDays : 0;
                if (arr == null) continue;
                for (int i = 0; i < arr.length(); i++) {
                    JSONObject o = arr.optJSONObject(i);
                    if (o == null || o.optBoolean("all_day", false)) continue;
                    String title = o.optString("title", "").trim();
                    if (title.isEmpty() || title.contains("跳过") || title.contains("[skip]")) continue;
                    String sRaw = o.optString("start", "");
                    String eRaw = o.optString("end", "");
                    if (!sRaw.contains("T") || !eRaw.contains("T")) continue;
                    try {
                        ZonedDateTime sdt = OffsetDateTime.parse(sRaw, DateTimeFormatter.ISO_OFFSET_DATE_TIME).atZoneSameInstant(zone).plusDays(shift);
                        ZonedDateTime edt = OffsetDateTime.parse(eRaw, DateTimeFormatter.ISO_OFFSET_DATE_TIME).atZoneSameInstant(zone).plusDays(shift);
                        if (!edt.isAfter(sdt)) continue;
                        TimedEv ev = new TimedEv();
                        ev.id = o.optString("id", sRaw + "_" + title);
                        ev.title = title;
                        ev.category = o.optString("category", "日程");
                        ev.source = o.optString("source", "");
                        ev.color = safeColor(o.optString("color", "#4FA882"), "#4FA882");
                        ev.start = sdt;
                        ev.end = edt;
                        all.add(ev);
                    } catch (Exception ignored) {
                    }
                }
            }

            Collections.sort(all, new Comparator<TimedEv>() {
                @Override
                public int compare(TimedEv a, TimedEv b) {
                    int c = a.start.compareTo(b.start);
                    return c != 0 ? c : a.end.compareTo(b.end);
                }
            });

            ZonedDateTime dayStart = today.atStartOfDay(zone);
            ZonedDateTime dayEnd = today.plusDays(1).atStartOfDay(zone);
            int totalToday = 0;
            int doneToday = 0;
            List<TimedEv> current = new ArrayList<>();
            TimedEv nextEv = null;

            for (TimedEv ev : all) {
                if (ev.start.isBefore(dayEnd) && ev.end.isAfter(dayStart)) {
                    totalToday++;
                    if (!ev.end.isAfter(now) || doneSet.contains(ev.id)) {
                        doneToday++;
                    }
                }
                if (!ev.start.isAfter(now) && ev.end.isAfter(now)) {
                    current.add(ev);
                } else if (ev.start.isAfter(now) && nextEv == null) {
                    nextEv = ev;
                }
            }
            snap.progressPill = "今日 " + doneToday + "/" + totalToday;

            if (!current.isEmpty()) {
                TimedEv cur = current.get(0);
                long totalSec = Math.max(1, Duration.between(cur.start, cur.end).getSeconds());
                long elapsedSec = Math.max(0, Duration.between(cur.start, now).getSeconds());
                long remSec = Math.max(0, Duration.between(now, cur.end).getSeconds());
                snap.nowTag = "● 此刻 · " + cur.category;
                snap.nowEnd = "至 " + fmtHM(cur.end, cur.start) + " · 剩 " + fmtBriefRem(remSec);
                snap.nowTitle = cur.title;
                snap.nowProgress = (int) Math.min(100, Math.max(2, (elapsedSec * 100) / totalSec));
                snap.nowColor = cur.color;
            } else if (nextEv != null && nextEv.start.toLocalDate().equals(today)) {
                long remSec = Math.max(0, Duration.between(now, nextEv.start).getSeconds());
                snap.nowTag = "● 此刻空档 · 缓冲休整";
                snap.nowEnd = "空档至 " + fmtHM(nextEv.start, null) + " · 剩 " + fmtBriefRem(remSec);
                snap.nowTitle = "当前空闲 · 间歇休整或自由安排";
                snap.nowProgress = 35;
                snap.nowColor = Color.parseColor("#56B6C2");
            } else {
                snap.nowTag = "● 今日日程已收官";
                snap.nowEnd = "已完成";
                snap.nowTitle = "今日既定任务全部结束，安心休整";
                snap.nowProgress = 100;
                snap.nowColor = Color.parseColor("#4FA882");
            }

            if (nextEv != null) {
                String dayPref = nextEv.start.toLocalDate().equals(today)
                        ? ""
                        : (nextEv.start.getMonthValue() + "/" + nextEv.start.getDayOfMonth() + " ");
                snap.nextSpan = "▸ 下一件 " + dayPref + fmtHM(nextEv.start, null) + "–" + fmtHM(nextEv.end, nextEv.start);
                snap.nextTitle = nextEv.title;
            } else {
                snap.nextSpan = "▸ 下一件";
                snap.nextTitle = "暂无后续定时日程";
            }
        } catch (Exception ignored) {
        }
        return snap;
    }
}
