package __PKG__;

import android.app.Notification;
import android.content.Context;
import android.os.Bundle;
import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;

/**
 * Reads payment alerts posted by the merchant apps in PayFilter.PAYMENT_APPS, and nothing else.
 * Android asks the owner to allow this in Settings, and they can switch it off there at any time.
 */
public class PayNotificationListener extends NotificationListenerService {
    @Override
    public void onNotificationPosted(StatusBarNotification sbn) {
        if (sbn == null) return;
        final Context app = getApplicationContext();
        if (!PayCapture.notificationsOn(app) || PayCapture.inbox(app) == null) return;
        final String pkg = sbn.getPackageName();
        if (!PayFilter.isPaymentApp(pkg)) return;
        Notification n = sbn.getNotification();
        if (n == null || n.extras == null) return;
        Bundle ex = n.extras;
        CharSequence title = ex.getCharSequence(Notification.EXTRA_TITLE);
        CharSequence big = ex.getCharSequence(Notification.EXTRA_BIG_TEXT);
        CharSequence body = big != null ? big : ex.getCharSequence(Notification.EXTRA_TEXT);
        final String text = ((title != null ? title + ". " : "") + (body != null ? body : "")).trim();
        if (!PayFilter.isUpiCredit(text)) return;
        final long when = sbn.getPostTime();
        new Thread(() -> PayCapture.submit(app, text, pkg, "notification", when), "bos-pay-notif").start();
    }
}
