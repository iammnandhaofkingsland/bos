import java.util.List;

/** Runs without Android: javac -d out ../java/PayFilter.java PayFilterTest.java && java -cp out PayFilterTest */
public class PayFilterTest {
    static int bad = 0;
    static void check(boolean ok, String what) { if (!ok) { bad++; System.out.println("FAIL " + what); } }
    public static void main(String[] a) throws Exception {
        Class<?> f = Class.forName(System.getProperty("pkg", "bos") + ".PayFilter");
        java.lang.reflect.Method credit = f.getMethod("isUpiCredit", String.class);
        java.lang.reflect.Method bank = f.getMethod("isBankSender", String.class);
        for (String s : List.of(
                "Rs.500.00 credited to a/c XXXXXX1234 on 25-11-26 by a/c linked to VPA ramesh.k@okaxis (UPI Ref No 433112345678).",
                "Dear UPI user A/C X1234 credited by Rs500.00 on date 25Nov26 trf from RAMESH KUMAR Refno 433112345679. -SBI",
                "INR 350.00 credited to A/c no. XX1234 on 25-11-26. Info- UPI/P2M/433112345681/LAKSHMI DEVI/Payment. - Axis Bank",
                "₹1,250 received from SURESH BABU via PhonePe. UPI Ref 433112345680",
                "Ganesh paid you ₹75"))
            check((Boolean) credit.invoke(null, s), "credit: " + s);
        for (String s : List.of(
                "123456 is your OTP for login. Do not share it with anyone.",
                "Rs.500.00 debited from a/c XX1234 on 25-11-26 to VPA shop@okhdfc (UPI Ref No 433112345690).",
                "Your EMI of Rs 2,000 is due on 30-11-26.",
                "Ramesh has requested money of Rs 500 on PhonePe.",
                "Hi, are you coming home for dinner?",
                "Get a loan offer of Rs 50,000 credited in minutes!"))
            check(!(Boolean) credit.invoke(null, s), "not credit: " + s);
        check((Boolean) bank.invoke(null, "VM-HDFCBK"), "bank sender");
        check((Boolean) bank.invoke(null, "AD-SBIUPI"), "bank sender 2");
        check(!(Boolean) bank.invoke(null, "+919845012345"), "person");
        check(!(Boolean) bank.invoke(null, "9845012345"), "person 2");
        System.out.println(bad == 0 ? "PayFilter: all checks passed" : bad + " checks failed");
        System.exit(bad == 0 ? 0 : 1);
    }
}
