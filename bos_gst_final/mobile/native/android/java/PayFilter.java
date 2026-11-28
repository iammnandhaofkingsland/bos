package __PKG__;

import java.util.Arrays;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Decides, on the phone, whether a message may leave it. Only a UPI credit (money coming IN) passes.
 * OTPs, debits, balance alerts, payment requests, offers and every personal message stop here and are
 * never sent to BOS. The server checks again, so a message that slips through is still not stored.
 */
public final class PayFilter {
    private PayFilter() {}

    private static final int CI = Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE;
    static final Pattern CREDIT = Pattern.compile(
            "\\b(credited|received|deposited|added to|has paid|paid you|sent you)\\b", CI);
    static final Pattern DEBIT = Pattern.compile(
            "\\b(debited|spent|withdrawn|paid to|sent to|transferred to)\\b", CI);
    static final Pattern NEVER = Pattern.compile(
            "\\b(otp|one[- ]time password|verification code|do not share|don't share|cvv|password|"
            + "request(?:ed)? (?:money|payment)|collect request|is requesting|due date|emi|loan|offer|lottery|reward points)\\b", CI);
    static final Pattern AMOUNT = Pattern.compile("(?:₹|\\brs\\.?|\\binr)\\s*[0-9][0-9,]*(?:\\.[0-9]{1,2})?", CI);

    /** Merchant apps whose payment alerts BOS may read. Nothing else is looked at. */
    public static final Set<String> PAYMENT_APPS = new HashSet<>(Arrays.asList(
            "com.phonepe.app.business",                       // PhonePe Business
            "com.paytm.business",                             // Paytm for Business
            "com.google.android.apps.nbu.paisa.merchant",     // Google Pay for Business
            "com.bharatpe.app",                               // BharatPe for Business
            "com.phonepe.app",                                // PhonePe (shops that use the personal app's QR)
            "net.one97.paytm",                                // Paytm
            "com.google.android.apps.nbu.paisa.user"          // Google Pay
    ));

    public static boolean isPaymentApp(String pkg) {
        return pkg != null && PAYMENT_APPS.contains(pkg);
    }

    /** Bank alerts come from short alphanumeric senders (VM-HDFCBK, AD-SBIUPI). A 10-digit number is a person. */
    public static boolean isBankSender(String sender) {
        if (sender == null) return false;
        String digits = sender.replaceAll("[^0-9]", "");
        return digits.length() < 10 && sender.matches(".*[A-Za-z].*");
    }

    public static boolean isUpiCredit(String text) {
        if (text == null) return false;
        String t = text.replaceAll("\\s+", " ").trim();
        if (t.isEmpty() || t.length() > 1200) return false;
        if (NEVER.matcher(t).find()) return false;
        Matcher c = CREDIT.matcher(t);
        if (!c.find()) return false;
        Matcher d = DEBIT.matcher(t);
        if (d.find() && d.start() < c.start()) return false;   // "debited ... credited to X" is money going out
        return AMOUNT.matcher(t).find();
    }

    public static String clip(String text) {
        String t = text.replaceAll("\\s+", " ").trim();
        return t.length() > 1200 ? t.substring(0, 1200) : t;
    }

    static String lower(String s) { return s == null ? "" : s.toLowerCase(Locale.ROOT); }
}
