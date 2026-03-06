"""Curated list of international destinations reachable from Chengdu (CTU).

Includes direct and 1-stop connections. Data sourced from airline schedules
and route databases. Each entry: (IATA, city_name, city_name_zh, country, region, is_direct).
"""

DESTINATIONS = [
    # East Asia
    ("NRT", "Tokyo Narita", "东京成田", "Japan", "East Asia", True),
    ("KIX", "Osaka Kansai", "大阪关西", "Japan", "East Asia", True),
    ("NGO", "Nagoya", "名古屋", "Japan", "East Asia", False),
    ("FUK", "Fukuoka", "福冈", "Japan", "East Asia", False),
    ("CTS", "Sapporo", "札幌", "Japan", "East Asia", False),
    ("ICN", "Seoul Incheon", "首尔仁川", "South Korea", "East Asia", True),
    ("PUS", "Busan", "釜山", "South Korea", "East Asia", False),
    ("CJU", "Jeju", "济州", "South Korea", "East Asia", False),
    ("HND", "Tokyo Haneda", "东京羽田", "Japan", "East Asia", False),

    # Southeast Asia
    ("BKK", "Bangkok", "曼谷", "Thailand", "Southeast Asia", True),
    ("DMK", "Bangkok Don Mueang", "曼谷廊曼", "Thailand", "Southeast Asia", False),
    ("CNX", "Chiang Mai", "清迈", "Thailand", "Southeast Asia", False),
    ("HKT", "Phuket", "普吉", "Thailand", "Southeast Asia", True),
    ("SGN", "Ho Chi Minh City", "胡志明市", "Vietnam", "Southeast Asia", True),
    ("HAN", "Hanoi", "河内", "Vietnam", "Southeast Asia", True),
    ("DAD", "Da Nang", "岘港", "Vietnam", "Southeast Asia", False),
    ("SIN", "Singapore", "新加坡", "Singapore", "Southeast Asia", True),
    ("KUL", "Kuala Lumpur", "吉隆坡", "Malaysia", "Southeast Asia", True),
    ("PEN", "Penang", "槟城", "Malaysia", "Southeast Asia", False),
    ("LGK", "Langkawi", "兰卡威", "Malaysia", "Southeast Asia", False),
    ("MNL", "Manila", "马尼拉", "Philippines", "Southeast Asia", True),
    ("CEB", "Cebu", "宿务", "Philippines", "Southeast Asia", False),
    ("CGK", "Jakarta", "雅加达", "Indonesia", "Southeast Asia", False),
    ("DPS", "Bali Denpasar", "巴厘岛", "Indonesia", "Southeast Asia", True),
    ("REP", "Siem Reap", "暹粒", "Cambodia", "Southeast Asia", True),
    ("PNH", "Phnom Penh", "金边", "Cambodia", "Southeast Asia", False),
    ("RGN", "Yangon", "仰光", "Myanmar", "Southeast Asia", False),
    ("VTE", "Vientiane", "万象", "Laos", "Southeast Asia", False),
    ("LPQ", "Luang Prabang", "琅勃拉邦", "Laos", "Southeast Asia", False),

    # South Asia
    ("DEL", "New Delhi", "新德里", "India", "South Asia", True),
    ("BOM", "Mumbai", "孟买", "India", "South Asia", False),
    ("BLR", "Bangalore", "班加罗尔", "India", "South Asia", False),
    ("CCU", "Kolkata", "加尔各答", "India", "South Asia", False),
    ("CMB", "Colombo", "科伦坡", "Sri Lanka", "South Asia", True),
    ("KTM", "Kathmandu", "加德满都", "Nepal", "South Asia", True),
    ("DAC", "Dhaka", "达卡", "Bangladesh", "South Asia", False),
    ("MLE", "Male", "马尔代夫", "Maldives", "South Asia", True),

    # Central Asia / Middle East
    ("DXB", "Dubai", "迪拜", "UAE", "Middle East", True),
    ("AUH", "Abu Dhabi", "阿布扎比", "UAE", "Middle East", False),
    ("DOH", "Doha", "多哈", "Qatar", "Middle East", True),
    ("IST", "Istanbul", "伊斯坦布尔", "Turkey", "Middle East", True),
    ("TLV", "Tel Aviv", "特拉维夫", "Israel", "Middle East", False),
    ("RUH", "Riyadh", "利雅得", "Saudi Arabia", "Middle East", False),
    ("JED", "Jeddah", "吉达", "Saudi Arabia", "Middle East", False),
    ("NQZ", "Astana", "阿斯塔纳", "Kazakhstan", "Central Asia", False),
    ("ALA", "Almaty", "阿拉木图", "Kazakhstan", "Central Asia", True),
    ("TAS", "Tashkent", "塔什干", "Uzbekistan", "Central Asia", False),

    # Europe
    ("LHR", "London Heathrow", "伦敦希思罗", "UK", "Europe", True),
    ("CDG", "Paris CDG", "巴黎戴高乐", "France", "Europe", True),
    ("FRA", "Frankfurt", "法兰克福", "Germany", "Europe", True),
    ("AMS", "Amsterdam", "阿姆斯特丹", "Netherlands", "Europe", False),
    ("FCO", "Rome", "罗马", "Italy", "Europe", True),
    ("MAD", "Madrid", "马德里", "Spain", "Europe", False),
    ("BCN", "Barcelona", "巴塞罗那", "Spain", "Europe", False),
    ("MUC", "Munich", "慕尼黑", "Germany", "Europe", False),
    ("ZRH", "Zurich", "苏黎世", "Switzerland", "Europe", False),
    ("VIE", "Vienna", "维也纳", "Austria", "Europe", False),
    ("CPH", "Copenhagen", "哥本哈根", "Denmark", "Europe", False),
    ("HEL", "Helsinki", "赫尔辛基", "Finland", "Europe", False),
    ("SVO", "Moscow", "莫斯科", "Russia", "Europe", True),
    ("LED", "St Petersburg", "圣彼得堡", "Russia", "Europe", False),
    ("ATH", "Athens", "雅典", "Greece", "Europe", False),
    ("PRG", "Prague", "布拉格", "Czech Republic", "Europe", False),

    # Oceania
    ("SYD", "Sydney", "悉尼", "Australia", "Oceania", True),
    ("MEL", "Melbourne", "墨尔本", "Australia", "Oceania", True),
    ("AKL", "Auckland", "奥克兰", "New Zealand", "Oceania", False),
    ("BNE", "Brisbane", "布里斯班", "Australia", "Oceania", False),

    # Africa
    ("CAI", "Cairo", "开罗", "Egypt", "Africa", False),
    ("ADD", "Addis Ababa", "亚的斯亚贝巴", "Ethiopia", "Africa", True),
    ("NBO", "Nairobi", "内罗毕", "Kenya", "Africa", False),
    ("JNB", "Johannesburg", "约翰内斯堡", "South Africa", "Africa", False),
    ("CMN", "Casablanca", "卡萨布兰卡", "Morocco", "Africa", False),

    # North America
    ("LAX", "Los Angeles", "洛杉矶", "USA", "North America", True),
    ("SFO", "San Francisco", "旧金山", "USA", "North America", True),
    ("JFK", "New York JFK", "纽约", "USA", "North America", False),
    ("YVR", "Vancouver", "温哥华", "Canada", "North America", False),
    ("YYZ", "Toronto", "多伦多", "Canada", "North America", False),
    ("ORD", "Chicago", "芝加哥", "USA", "North America", False),
    ("SEA", "Seattle", "西雅图", "USA", "North America", False),
]
