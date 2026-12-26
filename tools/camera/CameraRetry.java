package com.android.camera;

import android.app.Activity;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;
import java.lang.ref.WeakReference;

/** Recover from a transient provider disconnect while the foreground camera is visible. */
public final class CameraRetry implements Runnable {
    private static long lastAttempt = -30000;
    private static WeakReference<Activity> pending = new WeakReference<>(null);
    private final Activity activity;

    private CameraRetry(Activity a) { activity = a; }

    public static synchronized boolean schedule(Activity a) {
        if (a == null || a.isFinishing() || a.isDestroyed()) return false;
        if (pending.get() == a) return true;
        long now = SystemClock.elapsedRealtime();
        if (now - lastAttempt < 30000) return false;
        if (!new Handler(Looper.getMainLooper()).postDelayed(new CameraRetry(a), 1500))
            return false;
        pending = new WeakReference<>(a);
        lastAttempt = now;
        return true;
    }

    @Override public void run() {
        synchronized (CameraRetry.class) { pending.clear(); }
        if (activity.isDestroyed() || activity.isFinishing() || !activity.hasWindowFocus()) return;
        Log.w("M30sCamera", "Reopening after provider disconnect");
        activity.recreate();
    }
}
