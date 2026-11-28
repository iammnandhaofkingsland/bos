package __PKG__;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.provider.Telephony;
import android.telephony.SmsMessage;

/**
 * Wakes when an SMS arrives. Only bank credit alerts go further: the sender must be a bank's short code
 * (never a person's number) and the text must say money came in. Everything else is ignored right here.
 */
public class SmsReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null || !Telephony.Sms.Intents.SMS_RECEIVED_ACTION.equals(intent.getAction())) return;
        final Context app = context.getApplicationContext();
        if (!PayCapture.smsOn(app) || PayCapture.inbox(app) == null) return;
        SmsMessage[] parts = Telephony.Sms.Intents.getMessagesFromIntent(intent);
        if (parts == null || parts.length == 0 || parts[0] == null) return;
        final String sender = parts[0].getOriginatingAddress();
        if (!PayFilter.isBankSender(sender)) return;
        StringBuilder body = new StringBuilder();
        for (SmsMessage m : parts) if (m != null && m.getMessageBody() != null) body.append(m.getMessageBody());
        final String text = body.toString();
        if (!PayFilter.isUpiCredit(text)) return;
        final long when = parts[0].getTimestampMillis();
        final PendingResult done = goAsync();
        new Thread(() -> {
            try { PayCapture.submit(app, text, sender, "sms", when); } finally { done.finish(); }
        }, "bos-pay-sms").start();
    }
}
