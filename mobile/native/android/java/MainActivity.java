package __PKG__;

import android.Manifest;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.provider.Settings;

import androidx.annotation.NonNull;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;

import java.util.HashMap;
import java.util.Map;

import io.flutter.embedding.android.FlutterActivity;
import io.flutter.embedding.engine.FlutterEngine;
import io.flutter.plugin.common.MethodChannel;

/** The Flutter screen plus one channel, "bos/payments", that the web app reaches through window.BOSNative. */
public class MainActivity extends FlutterActivity {
    private static final int SMS_REQ = 4711;
    private MethodChannel.Result pendingSms;

    @Override
    public void configureFlutterEngine(@NonNull FlutterEngine engine) {
        super.configureFlutterEngine(engine);
        new MethodChannel(engine.getDartExecutor().getBinaryMessenger(), "bos/payments").setMethodCallHandler((call, result) -> {
            switch (call.method) {
                case "state": result.success(state()); break;
                case "link":
                    PayCapture.setInbox(this, (String) call.argument("url"));
                    PayCapture.flushInBackground(this);
                    result.success(state()); break;
                case "unlink": PayCapture.unlink(this); result.success(state()); break;
                case "sms": {
                    boolean on = Boolean.TRUE.equals(call.argument("on"));
                    if (!on) { PayCapture.set(this, "sms", false); result.success(state()); break; }
                    if (hasSms()) { PayCapture.set(this, "sms", true); result.success(state()); break; }
                    pendingSms = result;   // answered in onRequestPermissionsResult
                    ActivityCompat.requestPermissions(this, new String[]{Manifest.permission.RECEIVE_SMS}, SMS_REQ);
                    break;
                }
                case "notifications": {
                    boolean on = Boolean.TRUE.equals(call.argument("on"));
                    PayCapture.set(this, "notifications", on);
                    if (on && !listenerAllowed()) startActivity(new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS));
                    result.success(state()); break;
                }
                case "flush": PayCapture.flushInBackground(this); result.success(state()); break;
                default: result.notImplemented();
            }
        });
    }

    @Override
    protected void onResume() {
        super.onResume();
        PayCapture.flushInBackground(this);      // send anything that waited for the internet
    }

    @Override
    public void onRequestPermissionsResult(int code, @NonNull String[] perms, @NonNull int[] grants) {
        super.onRequestPermissionsResult(code, perms, grants);
        if (code == SMS_REQ && pendingSms != null) {
            PayCapture.set(this, "sms", hasSms());
            pendingSms.success(state());
            pendingSms = null;
        }
    }

    private boolean hasSms() {
        return ContextCompat.checkSelfPermission(this, Manifest.permission.RECEIVE_SMS) == PackageManager.PERMISSION_GRANTED;
    }

    private boolean listenerAllowed() {
        String flat = Settings.Secure.getString(getContentResolver(), "enabled_notification_listeners");
        return flat != null && flat.contains(new ComponentName(this, PayNotificationListener.class).flattenToString());
    }

    private Map<String, Object> state() {
        Map<String, Object> m = new HashMap<>();
        m.put("platform", "android");
        m.put("capture", true);
        m.put("linked", PayCapture.inbox(this) != null);
        m.put("sms", PayCapture.smsOn(this) && hasSms());
        m.put("smsPermission", hasSms());
        m.put("notifications", PayCapture.notificationsOn(this) && listenerAllowed());
        m.put("listenerAllowed", listenerAllowed());
        m.put("pending", PayCapture.pending(this));
        m.put("model", Build.MANUFACTURER + " " + Build.MODEL);
        return m;
    }
}
