"""Seed reference data: instruments, sectors, countries, macro drivers and relationship edges.

Instrument rows are listing facts (exchange symbol, sector). Driver -> sector edges are
*hypotheses* commonly cited in market commentary (e.g. crude oil is a major input for paint
makers). They are labelled basis="hypothesis" and every impact analysis says so; event studies on
stored data are what confirm or reject them. The user can add, change or remove edges."""
from __future__ import annotations

# symbol, name, exchange, country, currency, sector, industry, aliases, benchmark
INSTRUMENTS: list[tuple] = [
    # India (NSE symbols; ".NS" suffix in provider mapping)
    ("RELIANCE", "Reliance Industries", "NSE", "IN", "INR", "energy", "oil, gas and retail conglomerate", ["Reliance", "RIL", "Jio"], "NIFTY50"),
    ("TCS", "Tata Consultancy Services", "NSE", "IN", "INR", "it_services", "IT services", ["TCS", "Tata Consultancy"], "NIFTY50"),
    ("INFY", "Infosys", "NSE", "IN", "INR", "it_services", "IT services", ["Infosys"], "NIFTY50"),
    ("WIPRO", "Wipro", "NSE", "IN", "INR", "it_services", "IT services", ["Wipro"], "NIFTY50"),
    ("HCLTECH", "HCL Technologies", "NSE", "IN", "INR", "it_services", "IT services", ["HCLTech", "HCL Technologies"], "NIFTY50"),
    ("HDFCBANK", "HDFC Bank", "NSE", "IN", "INR", "banking", "private bank", ["HDFC Bank"], "NIFTY50"),
    ("ICICIBANK", "ICICI Bank", "NSE", "IN", "INR", "banking", "private bank", ["ICICI Bank"], "NIFTY50"),
    ("SBIN", "State Bank of India", "NSE", "IN", "INR", "banking", "public sector bank", ["SBI", "State Bank of India"], "NIFTY50"),
    ("KOTAKBANK", "Kotak Mahindra Bank", "NSE", "IN", "INR", "banking", "private bank", ["Kotak Mahindra Bank", "Kotak Bank"], "NIFTY50"),
    ("AXISBANK", "Axis Bank", "NSE", "IN", "INR", "banking", "private bank", ["Axis Bank"], "NIFTY50"),
    ("BAJFINANCE", "Bajaj Finance", "NSE", "IN", "INR", "nbfc", "consumer finance", ["Bajaj Finance"], "NIFTY50"),
    ("BHARTIARTL", "Bharti Airtel", "NSE", "IN", "INR", "telecom", "telecom services", ["Airtel", "Bharti Airtel"], "NIFTY50"),
    ("ITC", "ITC", "NSE", "IN", "INR", "fmcg", "FMCG and tobacco", ["ITC Ltd"], "NIFTY50"),
    ("HINDUNILVR", "Hindustan Unilever", "NSE", "IN", "INR", "fmcg", "FMCG", ["Hindustan Unilever", "HUL"], "NIFTY50"),
    ("ASIANPAINT", "Asian Paints", "NSE", "IN", "INR", "paints", "decorative paints", ["Asian Paints"], "NIFTY50"),
    ("LT", "Larsen & Toubro", "NSE", "IN", "INR", "capital_goods", "engineering and construction", ["L&T", "Larsen & Toubro", "Larsen and Toubro"], "NIFTY50"),
    ("MARUTI", "Maruti Suzuki India", "NSE", "IN", "INR", "autos", "passenger vehicles", ["Maruti", "Maruti Suzuki"], "NIFTY50"),
    ("M&M", "Mahindra & Mahindra", "NSE", "IN", "INR", "autos", "vehicles and tractors", ["Mahindra & Mahindra", "Mahindra and Mahindra", "M&M"], "NIFTY50"),
    ("SUNPHARMA", "Sun Pharmaceutical Industries", "NSE", "IN", "INR", "pharma", "pharmaceuticals", ["Sun Pharma"], "NIFTY50"),
    ("TATASTEEL", "Tata Steel", "NSE", "IN", "INR", "metals", "steel", ["Tata Steel"], "NIFTY50"),
    ("ONGC", "Oil and Natural Gas Corporation", "NSE", "IN", "INR", "energy", "oil and gas exploration", ["ONGC"], "NIFTY50"),
    ("COALINDIA", "Coal India", "NSE", "IN", "INR", "mining", "coal mining", ["Coal India"], "NIFTY50"),
    ("NTPC", "NTPC", "NSE", "IN", "INR", "power", "power generation", ["NTPC"], "NIFTY50"),
    ("POWERGRID", "Power Grid Corporation of India", "NSE", "IN", "INR", "power", "power transmission", ["Power Grid"], "NIFTY50"),
    ("ULTRACEMCO", "UltraTech Cement", "NSE", "IN", "INR", "cement", "cement", ["UltraTech", "UltraTech Cement"], "NIFTY50"),
    ("TITAN", "Titan Company", "NSE", "IN", "INR", "consumer_discretionary", "jewellery and watches", ["Titan Company"], "NIFTY50"),
    ("ADANIENT", "Adani Enterprises", "NSE", "IN", "INR", "conglomerate", "diversified", ["Adani Enterprises"], "NIFTY50"),
    ("HAL", "Hindustan Aeronautics", "NSE", "IN", "INR", "defence", "aerospace and defence", ["HAL", "Hindustan Aeronautics"], "NIFTY50"),
    ("NIFTY50", "NIFTY 50 index", "NSE", "IN", "INR", "index", "broad market index", ["Nifty", "Nifty 50", "NIFTY"], ""),
    ("SENSEX", "S&P BSE SENSEX", "BSE", "IN", "INR", "index", "broad market index", ["Sensex"], ""),
    # United States
    ("AAPL", "Apple", "NASDAQ", "US", "USD", "tech_hardware", "consumer electronics", ["Apple"], "SPX"),
    ("MSFT", "Microsoft", "NASDAQ", "US", "USD", "software", "software and cloud", ["Microsoft"], "SPX"),
    ("NVDA", "NVIDIA", "NASDAQ", "US", "USD", "semiconductors", "GPUs and AI accelerators", ["Nvidia", "NVIDIA"], "SPX"),
    ("AMD", "Advanced Micro Devices", "NASDAQ", "US", "USD", "semiconductors", "processors", ["AMD"], "SPX"),
    ("TSM", "Taiwan Semiconductor Manufacturing (ADR)", "NYSE", "TW", "USD", "semiconductors", "foundry", ["TSMC", "Taiwan Semiconductor"], "SPX"),
    ("GOOGL", "Alphabet", "NASDAQ", "US", "USD", "software", "internet and cloud", ["Alphabet", "Google"], "SPX"),
    ("AMZN", "Amazon", "NASDAQ", "US", "USD", "consumer_discretionary", "e-commerce and cloud", ["Amazon", "AWS"], "SPX"),
    ("META", "Meta Platforms", "NASDAQ", "US", "USD", "software", "social media", ["Meta", "Facebook"], "SPX"),
    ("TSLA", "Tesla", "NASDAQ", "US", "USD", "autos", "electric vehicles", ["Tesla"], "SPX"),
    ("SPX", "S&P 500 index", "NYSE", "US", "USD", "index", "broad market index", ["S&P 500", "S&P500"], ""),
]

SECTORS = {
    "energy": "Energy (oil and gas)", "it_services": "IT services", "banking": "Banking", "nbfc": "Non-bank finance",
    "telecom": "Telecom", "fmcg": "FMCG", "paints": "Paints", "capital_goods": "Capital goods", "autos": "Autos",
    "pharma": "Pharma", "metals": "Metals", "mining": "Mining", "power": "Power", "cement": "Cement",
    "consumer_discretionary": "Consumer discretionary", "conglomerate": "Conglomerates", "defence": "Defence",
    "tech_hardware": "Tech hardware", "software": "Software and internet", "semiconductors": "Semiconductors",
    "airlines": "Airlines", "real_estate": "Real estate",
}

COUNTRIES = {
    "IN": ["India", "Indian", "New Delhi", "Mumbai"], "US": ["United States", "U.S.", "US ", "American", "Washington"],
    "CN": ["China", "Chinese", "Beijing"], "TW": ["Taiwan", "Taiwanese"], "JP": ["Japan", "Japanese", "Tokyo"],
    "KR": ["South Korea", "Korean", "Seoul"], "GB": ["Britain", "United Kingdom", "UK ", "British", "London"],
    "DE": ["Germany", "German", "Berlin"], "FR": ["France", "French", "Paris"], "RU": ["Russia", "Russian", "Moscow"],
    "UA": ["Ukraine", "Ukrainian", "Kyiv"], "SA": ["Saudi Arabia", "Saudi", "Riyadh"], "IR": ["Iran", "Iranian", "Tehran"],
    "IL": ["Israel", "Israeli"], "AE": ["UAE", "United Arab Emirates", "Dubai", "Abu Dhabi"], "EU": ["European Union", "EU ", "Eurozone", "Brussels"],
    "PK": ["Pakistan", "Pakistani"], "BD": ["Bangladesh"], "SG": ["Singapore"], "AU": ["Australia", "Australian"],
}

# Macro drivers an event can move. Detected from text by keyword rules in impact.py.
DRIVERS = {
    "crude_oil": "Crude oil price", "interest_rates_in": "Indian interest rates (RBI)", "interest_rates_us": "US interest rates (Fed)",
    "inr_usd": "Rupee versus dollar", "semiconductor_supply": "Semiconductor supply", "ai_adoption": "AI adoption and spending",
    "monsoon": "Monsoon and rural demand", "defence_spending": "Defence spending", "infra_capex": "Government infrastructure capex",
    "metal_prices": "Metal prices", "us_tech_demand": "US enterprise IT demand", "pharma_regulation": "US FDA and pharma regulation",
    "geopolitical_risk": "Geopolitical risk", "trade_tariffs": "Tariffs and trade restrictions",
}

# (driver, sector, polarity, note). polarity: +1 = driver UP tends to help the sector, -1 = hurt.
# For "risk" drivers (supply disruption, geopolitical risk, tariffs) "up" means the risk increases.
HYPOTHESIS_EDGES: list[tuple[str, str, float, str]] = [
    ("crude_oil", "paints", -1, "crude derivatives are a major raw material"),
    ("crude_oil", "airlines", -1, "jet fuel is the largest cost"),
    ("crude_oil", "energy", +1, "upstream producers realise higher prices (refiners and retail mixed)"),
    ("crude_oil", "autos", -0.5, "fuel costs weigh on demand"),
    ("interest_rates_in", "banking", -0.3, "mixed: margins vs credit growth and bond losses"),
    ("interest_rates_in", "nbfc", -1, "funding costs rise"),
    ("interest_rates_in", "real_estate", -1, "mortgage affordability falls"),
    ("interest_rates_in", "autos", -0.5, "vehicle loans get costlier"),
    ("interest_rates_us", "it_services", -0.5, "tighter US conditions can slow client spending"),
    ("inr_usd", "it_services", +1, "a weaker rupee (USD/INR up) lifts export revenue in rupees"),
    ("inr_usd", "pharma", +0.5, "export earners benefit from a weaker rupee"),
    ("inr_usd", "energy", -0.5, "oil importers pay more in rupees"),
    ("semiconductor_supply", "autos", -1, "chip shortages have halted vehicle production before"),
    ("semiconductor_supply", "tech_hardware", -1, "component shortages limit shipments"),
    ("semiconductor_supply", "semiconductors", +0.3, "mixed: pricing power vs lost volume"),
    ("ai_adoption", "semiconductors", +1, "AI accelerators and memory demand"),
    ("ai_adoption", "software", +0.5, "cloud and AI platform revenue"),
    ("ai_adoption", "it_services", 0, "uncertain: new projects vs automation of services work"),
    ("ai_adoption", "power", +0.5, "data-centre electricity demand"),
    ("monsoon", "fmcg", +1, "rural consumption"), ("monsoon", "autos", +0.5, "tractors and two-wheelers"),
    ("defence_spending", "defence", +1, "order books"),
    ("infra_capex", "capital_goods", +1, "order inflows"), ("infra_capex", "cement", +1, "construction demand"),
    ("infra_capex", "metals", +0.5, "steel demand"),
    ("metal_prices", "metals", +1, "realisations"), ("metal_prices", "autos", -0.5, "input costs"),
    ("us_tech_demand", "it_services", +1, "North America is the largest market for Indian IT"),
    ("pharma_regulation", "pharma", -1, "warning letters and import alerts hit US generics sales"),
    ("geopolitical_risk", "defence", +0.5, "defence demand"), ("geopolitical_risk", "energy", +0.5, "oil risk premium"),
    ("geopolitical_risk", "airlines", -1, "fuel and route disruption"),
    ("trade_tariffs", "it_services", -0.3, "uncertain demand"), ("trade_tariffs", "tech_hardware", -1, "import costs"),
    ("trade_tariffs", "semiconductors", -0.5, "export restrictions"),
]
