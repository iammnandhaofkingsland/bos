"""The nine MSME types BOS supports out of the box: labels, starter catalogue, parties,
operations data and the example sentences shown as 'Try saying…' chips."""
from __future__ import annotations

BUSINESS_TYPES: dict[str, dict] = {
 "kirana": {
  "label": "Kirana Store", "icon": "storefront", "agents": ["ledger", "inventory", "collections", "analytics"],
  "examples": {
   "en": ["Ramesh took 10 kg rice and 5 litres oil on credit", "Suresh paid 2000 by UPI", "What's low on stock?", "How much does Ramesh owe?"],
   "hi": ["Ramesh ko 2 kilo cheeni aur 1 litre tel udhaar", "Suresh ne 500 rupaye diye", "Aaj kitna sale hua?", "Kya kya khatam ho raha hai?"],
  },
  "items": [
   # name, unit, sale, cost, stock, reorder, category, aliases
   ("Rice", "kg", 52, 45, 180, 50, "Staples", []), ("Wheat Atta", "kg", 42, 36, 120, 40, "Staples", []),
   ("Toor Dal", "kg", 145, 128, 45, 20, "Staples", []), ("Sugar", "kg", 45, 40, 22, 25, "Staples", []),
   ("Cooking Oil", "l", 155, 138, 60, 20, "Staples", []), ("Salt", "packet", 25, 20, 80, 20, "Staples", []),
   ("Tea Powder", "packet", 140, 118, 12, 15, "Beverages", []), ("Milk", "packet", 30, 27, 40, 20, "Dairy", []),
   ("Eggs", "pcs", 7, 5.5, 210, 60, "Dairy", []), ("Biscuits", "packet", 10, 8.5, 150, 40, "Snacks", []),
   ("Soap", "pcs", 38, 31, 48, 24, "Personal care", []), ("Onion", "kg", 40, 32, 24, 30, "Vegetables", []),
   ("Potato", "kg", 30, 22, 60, 30, "Vegetables", []),
  ],
  "customers": [("Ramesh Kumar", "9845012345", ["Ramesh"]), ("Suresh Patel", "9845023456", ["Suresh"]),
                ("Anita Sharma", "9845034567", ["Anita"]), ("Mohammed Irfan", "9845045678", ["Irfan"]),
                ("Priya Nair", "9845056789", ["Priya"]), ("Lakshmi Devi", "9845067890", ["Lakshmi"])],
  "suppliers": [("Gupta Traders", "9880011223", ["Gupta"]), ("Shree Balaji Wholesale", "9880022334", ["Balaji"])],
  "daily_sales": (14, 26), "ticket": (60, 900), "credit_share": 0.18,
 },
 "construction": {
  "label": "Construction Materials", "icon": "foundation", "agents": ["ledger", "inventory", "collections", "analytics"],
  "examples": {
   "en": ["Sold 100 bags of UltraTech cement to Ramesh Builders on credit for forty-two thousand rupees",
          "Patil Developers paid 1.5 lakh by NEFT", "How much cement is left?", "Who owes me the most?"],
   "hi": ["Ramesh Builders ko 50 bori cement becha, amount 21000, udhaar", "Patil Developers ne 50000 diye", "Kitna sariya bacha hai?", "Total udhaar kitna hai?"],
  },
  "items": [
   ("UltraTech Cement 50kg", "bag", 420, 385, 380, 100, "Cement", ["ultratech", "ultratech cement", "cement", "ultra tech"]),
   ("ACC Cement 50kg", "bag", 410, 378, 160, 80, "Cement", ["acc", "acc cement"]),
   ("TMT Steel Bar 12mm", "kg", 68, 61, 2400, 800, "Steel", ["tmt", "steel", "saria", "sariya", "rod", "rods"]),
   ("River Sand", "ton", 1800, 1450, 22, 10, "Aggregates", ["sand", "ret", "reti"]),
   ("Bricks", "pcs", 9, 7, 18000, 5000, "Masonry", ["brick", "eent", "eet"]),
   ("20mm Aggregate", "ton", 1500, 1200, 30, 10, "Aggregates", ["jelly", "gitti", "aggregate", "metal"]),
   ("Binding Wire", "kg", 85, 72, 140, 50, "Steel", ["wire", "binding wire"]),
   ("Wall Putty 40kg", "bag", 780, 690, 18, 20, "Finishing", ["putty", "wall putty"]),
  ],
  "customers": [("Ramesh Builders", "9900112233", ["Ramesh"]), ("Sri Sai Constructions", "9900223344", ["Sai Constructions", "Sri Sai"]),
                ("Patil Developers", "9900334455", ["Patil"]), ("Venkatesh Contractor", "9900445566", ["Venkatesh"]),
                ("Green Homes Pvt Ltd", "9900556677", ["Green Homes"])],
  "suppliers": [("Karnataka Cement Agencies", "9811100022", ["Cement Agencies"]), ("Deccan Steel Stockist", "9811100033", ["Deccan Steel"])],
  "daily_sales": (3, 7), "ticket": (8000, 90000), "credit_share": 0.55,
 },
 "wholesale": {
  "label": "Wholesale Distributor", "icon": "local_shipping", "agents": ["orders", "ledger", "inventory", "collections", "analytics"],
  "examples": {
   "en": ["Sharma Stores ordered 20 Coke crates and 10 biscuit cartons", "Gupta Kirana paid 12000 by UPI", "How many orders are pending?", "What should I reorder?"],
   "hi": ["Sharma Stores ne 20 peti Coke aur 10 carton biscuit order kiya", "Gupta Kirana ne 12000 diye", "Kitne order baaki hain?", "Kya khatam ho raha hai?"],
  },
  "items": [
   ("Coca-Cola 300ml Crate", "crate", 480, 430, 140, 40, "Beverages", ["coke", "coca cola", "cola", "coke crate"]),
   ("Parle-G Biscuits Carton", "carton", 1150, 1040, 60, 20, "Biscuits", ["biscuit", "biscuits", "parle g", "parle-g"]),
   ("Maggi Noodles Carton", "carton", 1320, 1210, 45, 15, "Foods", ["maggi", "noodles"]),
   ("Surf Excel 1kg Carton", "carton", 2100, 1930, 22, 10, "Home care", ["surf", "surf excel", "detergent"]),
   ("Colgate 100g Carton", "carton", 1850, 1700, 18, 10, "Personal care", ["colgate", "toothpaste"]),
   ("Tata Salt Carton", "carton", 560, 505, 70, 20, "Foods", ["salt", "tata salt", "namak"]),
   ("Aashirvaad Atta 10kg", "bag", 470, 430, 90, 30, "Foods", ["atta", "aashirvaad"]),
  ],
  "customers": [("Sharma Stores", "9740011122", ["Sharma"]), ("Gupta Kirana", "9740022233", ["Gupta"]),
                ("Balaji Supermarket", "9740033344", ["Balaji"]), ("New Krishna Stores", "9740044455", ["Krishna Stores"]),
                ("Royal Bakery", "9740055566", ["Royal"])],
  "suppliers": [("City Beverages Depot", "9700012345", ["Beverages Depot"]), ("Metro FMCG Agencies", "9700023456", ["Metro FMCG"])],
  "daily_sales": (6, 12), "ticket": (2500, 30000), "credit_share": 0.6,
 },
 "manufacturing": {
  "label": "Manufacturing Unit", "icon": "precision_manufacturing", "agents": ["production", "inventory", "ledger", "analytics"],
  "examples": {
   "en": ["Completed 500 shirts for the export order", "Used 300 metres fabric", "How is the export order going?", "Today's production?"],
   "hi": ["Export order ke liye 500 shirt taiyar", "300 meter kapda use hua", "Export order kitna hua?", "Aaj kitna production hua?"],
  },
  "items": [
   ("Shirts", "pcs", 380, 240, 1200, 0, "Finished goods", ["shirt", "shirts"]),
   ("Trousers", "pcs", 520, 330, 640, 0, "Finished goods", ["trouser", "trousers", "pant", "pants"]),
   ("Cotton Fabric", "m", 120, 95, 5200, 1500, "Raw material", ["fabric", "cloth", "kapda", "cotton"]),
   ("Buttons", "pcs", 1.2, 0.8, 42000, 10000, "Trims", ["button", "buttons"]),
   ("Thread Cones", "pcs", 65, 48, 260, 100, "Trims", ["thread", "dhaga", "cone", "cones"]),
   ("Packing Cartons", "pcs", 28, 22, 380, 200, "Packaging", ["carton", "cartons", "box"]),
  ],
  "customers": [("Nordic Apparel AB (Export)", "9600011122", ["Nordic", "export buyer"]), ("City Fashion Retail", "9600022233", ["City Fashion"])],
  "suppliers": [("Tiruppur Cotton Mills", "9600033344", ["Cotton Mills"]), ("Sree Trims & Accessories", "9600044455", ["Trims"])],
  "production": [("Export order", "Shirts", 5000, 3200, 600, 6, "Nordic Apparel AB (Export)"),
                 ("Domestic order", "Trousers", 1500, 900, 250, 10, "City Fashion Retail")],
  "daily_sales": (0, 2), "ticket": (40000, 180000), "credit_share": 0.7,
 },
 "logistics": {
  "label": "Logistics Company", "icon": "local_shipping", "agents": ["logistics", "ledger", "collections", "analytics"],
  "examples": {
   "en": ["Truck KA01AB1234 completed delivery in Hyderabad", "Paid 8500 for diesel", "How many trucks are on the road?", "Who owes me freight?"],
   "hi": ["KA01AB1234 gaadi Hyderabad pahunch gayi", "8500 ka diesel bhara", "Kitni gaadiyan raste mein hain?", "Kiska bhada baaki hai?"],
  },
  "items": [("Freight Service", "trip", 28000, 0, 0, 0, "Service", ["freight", "bhada", "trip"])],
  "customers": [("Sharma Distributors", "9886011122", ["Sharma"]), ("Kaveri Agro Exports", "9886022233", ["Kaveri"]),
                ("Deccan Steel Traders", "9886033344", ["Deccan"]), ("Malnad Coffee Works", "9886044455", ["Malnad"])],
  "suppliers": [("Indian Oil Fuel Station NH44", "9886055566", ["fuel station", "petrol pump"])],
  "vehicles": [("KA01AB1234", "truck", "Raju"), ("KA05MN4321", "truck", "Imran"), ("TN09BX7788", "container", "Selvam"),
               ("AP16CD2468", "truck", "Srinivas"), ("MH12EF1357", "trailer", "Ganesh")],
  "trips": [("KA01AB1234", "Bengaluru", "Hyderabad", "Sharma Distributors", 28000),
            ("TN09BX7788", "Chennai", "Bengaluru", "Kaveri Agro Exports", 22000),
            ("AP16CD2468", "Vijayawada", "Hosur", "Deccan Steel Traders", 26000)],
  "daily_sales": (2, 4), "ticket": (15000, 42000), "credit_share": 0.75,
 },
 "medical": {
  "label": "Medical Distributor", "icon": "medication", "agents": ["ledger", "inventory", "collections", "analytics"],
  "examples": {
   "en": ["Sold 30 strips Dolo 650 to Sri Ganesh Medicals on credit", "Life Care Pharmacy paid 9000", "Which medicines are expiring soon?", "What's low on stock?"],
   "hi": ["Sri Ganesh Medicals ko 30 strip Dolo udhaar", "Life Care Pharmacy ne 9000 diye", "Kaun si dawai khatam ho rahi hai?", "Aaj ka sale kitna?"],
  },
  "items": [
   ("Paracetamol 500", "strip", 20, 14, 900, 300, "Analgesic", ["paracetamol", "crocin", "calpol"]),
   ("Dolo 650", "strip", 31, 22, 540, 200, "Analgesic", ["dolo", "dolo 650"]),
   ("Amoxicillin 500", "strip", 85, 62, 120, 100, "Antibiotic", ["amoxicillin", "amox", "mox"]),
   ("Cough Syrup 100ml", "bottle", 98, 72, 120, 50, "Respiratory", ["cough syrup", "syrup", "benadryl"]),
   ("ORS Sachet", "packet", 21, 15, 400, 150, "Hydration", ["ors", "electral"]),
   ("Vitamin C Tablets", "strip", 34, 24, 260, 80, "Supplements", ["vitamin c", "limcee"]),
   ("Insulin Pen", "pcs", 540, 455, 26, 20, "Diabetes", ["insulin"]),
  ],
  "expiry_days": {"Amoxicillin 500": 38, "Cough Syrup 100ml": 52, "Insulin Pen": 120},
  "customers": [("Sri Ganesh Medicals", "9945011122", ["Ganesh Medicals", "Ganesh"]), ("Life Care Pharmacy", "9945022233", ["Life Care"]),
                ("City Hospital Dispensary", "9945033344", ["City Hospital"]), ("Arogya Clinic", "9945044455", ["Arogya"])],
  "suppliers": [("Nova Pharma Distributors", "9945055566", ["Nova Pharma"])],
  "daily_sales": (5, 10), "ticket": (1500, 14000), "credit_share": 0.5,
 },
 "textile": {
  "label": "Textile Manufacturer", "icon": "checkroom", "agents": ["production", "inventory", "ledger", "analytics"],
  "examples": {
   "en": ["Completed 120 sarees for the Diwali batch", "Sold 400 metres cotton fabric to Lakshmi Silks for 48000", "How is the Diwali batch going?", "How much yarn is left?"],
   "hi": ["Diwali batch ke liye 120 saree taiyar", "Lakshmi Silks ko 400 meter kapda becha 48000 mein", "Diwali batch kitna hua?", "Kitna dhaga bacha hai?"],
  },
  "items": [
   ("Sarees", "pcs", 1450, 920, 340, 0, "Finished goods", ["saree", "sarees", "sari"]),
   ("Cotton Fabric", "m", 120, 88, 6400, 2000, "Finished goods", ["fabric", "cloth", "kapda", "cotton"]),
   ("Cotton Yarn", "kg", 310, 265, 820, 300, "Raw material", ["yarn", "dhaga", "thread"]),
   ("Reactive Dye", "kg", 640, 560, 48, 25, "Raw material", ["dye", "colour", "rang"]),
   ("Zari Roll", "roll", 900, 760, 34, 20, "Raw material", ["zari"]),
  ],
  "customers": [("Lakshmi Silks", "9500011122", ["Lakshmi"]), ("Kanchi Sarees Emporium", "9500022233", ["Kanchi"]),
                ("Surat Textile Hub", "9500033344", ["Surat"])],
  "suppliers": [("Erode Yarn Traders", "9500044455", ["Erode Yarn"])],
  "production": [("Diwali batch", "Sarees", 1200, 780, 120, 8, "Kanchi Sarees Emporium")],
  "daily_sales": (1, 3), "ticket": (18000, 95000), "credit_share": 0.6,
 },
 "retail": {
  "label": "Small Retail", "icon": "shopping_bag", "agents": ["ledger", "inventory", "collections", "analytics"],
  "examples": {
   "en": ["Sold 5 notebooks and 10 pens for 450 cash", "Anil took 2 school bags on credit", "Aaj ka sale?", "What's low on stock?"],
   "hi": ["5 notebook aur 10 pen becha 450 cash", "Anil ko 2 school bag udhaar", "Aaj kitna sale hua?", "Kya khatam ho raha hai?"],
  },
  "items": [
   ("Notebook", "pcs", 60, 42, 240, 60, "Stationery", ["notebook", "notebooks", "copy", "copies"]),
   ("Ball Pen", "pcs", 15, 9, 500, 100, "Stationery", ["pen", "pens", "ball pen"]),
   ("A4 Paper Ream", "packet", 340, 290, 30, 10, "Stationery", ["a4", "paper", "ream"]),
   ("Geometry Box", "pcs", 140, 98, 36, 15, "Stationery", ["geometry box", "compass box"]),
   ("School Bag", "pcs", 850, 610, 14, 10, "Bags", ["school bag", "bag", "bags"]),
   ("Water Bottle", "pcs", 220, 150, 40, 15, "Accessories", ["bottle", "water bottle"]),
  ],
  "customers": [("Anil Reddy", "9876011122", ["Anil"]), ("Sunita Joshi", "9876022233", ["Sunita"]), ("St. Mary's School", "9876033344", ["St Marys", "school"])],
  "suppliers": [("Navneet Stationery Depot", "9876044455", ["Navneet"])],
  "daily_sales": (10, 20), "ticket": (40, 1600), "credit_share": 0.12,
 },
 "services": {
  "label": "Service Business", "icon": "handyman", "agents": ["ledger", "collections", "analytics"],
  "examples": {
   "en": ["AC service for Mehta Residence, 1200 rupees, paid by UPI", "Fixed wiring at Rao Clinic for 3500 on credit", "Who hasn't paid yet?", "Today's earnings?"],
   "hi": ["Mehta ji ka AC service kiya, 1200 UPI se", "Rao Clinic ki wiring theek ki, 3500 udhaar", "Kiska paisa baaki hai?", "Aaj kitni kamai hui?"],
  },
  "items": [
   ("AC Service", "job", 1200, 350, 0, 0, "Service", ["ac service", "ac", "service"]),
   ("Wiring Repair", "job", 3500, 1200, 0, 0, "Service", ["wiring", "wiring repair", "electrical"]),
   ("Fan Installation", "job", 450, 120, 0, 0, "Service", ["fan", "fan installation"]),
   ("Inverter Battery Check", "job", 600, 150, 0, 0, "Service", ["inverter", "battery"]),
  ],
  "service": True,
  "customers": [("Mehta Residence", "9822011122", ["Mehta", "Mehta ji"]), ("Rao Clinic", "9822022233", ["Rao"]),
                ("Green Valley Apartments", "9822033344", ["Green Valley"])],
  "suppliers": [("Havells Electrical Store", "9822044455", ["Havells"])],
  "daily_sales": (2, 6), "ticket": (450, 4500), "credit_share": 0.3,
 },
}

# Generic 'Try saying…' chips for the six languages without per-industry sentences
def examples_for(btype: str, lang: str) -> list[str]:
    """The 'Try saying…' sentences for this kind of business, in the owner's language."""
    from app.services.examples import EXAMPLES
    t = BUSINESS_TYPES.get(btype, BUSINESS_TYPES["kirana"])
    if lang in t["examples"]:
        return t["examples"][lang]
    return EXAMPLES.get(btype, EXAMPLES["kirana"]).get(lang) or t["examples"]["en"]
