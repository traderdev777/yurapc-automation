"""Verified YURATECH GLOBAL PVT. LTD. (YURAPC) OEM profile, certifications, and tender dataset."""

from app.models import Certificate, CompanyProfile, Tender

# Sources: yurapc.com, yuratechglobal.com, and public MCA/GST filings (FY25).
DEFAULT_COMPANY = CompanyProfile(
    name="YURATECH GLOBAL PRIVATE LIMITED (YURAPC)",
    cin="U72100MH2019PTC331014",
    gstin="27AABCY1647F1ZC",
    hq="128, Mastermind 1, Royal Palms, Aarey Colony, Goregaon East, Mumbai - 400065, Maharashtra",
    plant_capacity_units=45000,  # Editable planning estimate (not published on website)
    annual_turnover_cr=55.52,    # MCA FY25 reported revenue (+429.48% YoY)
    net_worth_cr=1.0,            # Editable planning estimate (FY25 reported under Rs 1 Cr; verify audited BS)
    local_content_pct=58.0,      # Editable estimate; YD100/YA100/YW100/YM100 are Make in India (YT100 origin unstated)
    gem_rating=4.5,              # Editable estimate (confirm live GeM dashboard rating)
    service_centers=24,          # Editable estimate (confirm live pan-India ASP count)
    msme_status="Small",         # DPIIT-recognised Startup; eligible for turnover/EMD relaxation claims
    margin_floor_pct=11.0,
    target_regions=["Pan-India", "West", "North", "South", "Central"],
    products=[
        "Desktops",
        "All-in-One PCs",
        "Workstations",
        "Tablets",
        "Monitors",
        "Thin Clients",
    ],
    held_certs=[
        "iso9001",
        "iso14001",
        "iso20000",
        "iso45001",
        "bis_crs",
        "mii_class1",
        "gem_oem",
        "rohs",
        "energy_star",
        "msme_udyam",
        "ce_fcc_ul",
    ],
    keywords=[
        "yurapc", "yd100", "ya100", "yw100", "yt100", "ym100", "yuratab",
        "desktop", "tower", "sff", "tiny", "aio", "all-in-one", "workstation",
        "tablet", "android", "monitor", "ips", "thin client", "intel", "amd",
        "nvidia", "rtx", "bis", "rohs", "ce", "fcc", "ul", "bee", "make in india",
        "gem", "on-site", "warranty", "tool-less", "webcam",
    ],
)

CERTIFICATES: list[Certificate] = [
    Certificate("iso9001", "ISO 9001:2015", "Quality Management System", "Published on yurapc.com", "Quality & Mgmt", 2.5, 6, 3, 5, ["Annual surveillance audit", "Verify validity date", "GeM vault refresh"]),
    Certificate("iso14001", "ISO 14001:2015", "Environmental Management", "Published on yurapc.com", "Green & Sustainability", 2.8, 7, 3, 3, ["Annual surveillance", "Maintain waste logs", "Link to GeM green tag"]),
    Certificate("iso20000", "ISO/IEC 20000-1:2018", "IT Service Management", "Published on yurapc.com", "Quality & Mgmt", 4.8, 9, 3, 6, ["Track complaint-register MTTR", "Audit RMA spares", "Attach to 3/5-yr SLA bids"]),
    Certificate("iso27001", "ISO/IEC 27001:2022", "ISMS (Upgrade from 2013!)", "BSI / SGS India", "Cyber & Security", 3.8, 6, 3, 10, ["Gap check vs 2013 cert (yurapc.com shows 2013)", "Map 93 Annex A controls", "Stage-2 transition audit", "Issue 2022 cert", "Replace in GeM & bank dossiers"]),
    Certificate("iso45001", "ISO 45001:2018", "Occupational Health & Safety", "Published on yurapc.com", "Quality & Mgmt", 3.0, 6, 3, 3, ["ESD & safety drills", "Annual audit", "Attach to PSU bids"]),
    Certificate("bis_crs", "BIS / ISI CRS (IS 13252)", "Compulsory Registration Scheme", "BIS India", "Compliance & EPR", 3.2, 5, 2, 10, ["Verify R-number coverage across YD100/YA100/YW100/YM100/YT100", "Renewal tracking", "Series inclusion"]),
    Certificate("mii_class1", "MII Class-I (>=50%)", "Make in India CA Self-Cert", "DPIIT / Cost Accountant", "Compliance & EPR", 1.2, 2, 1, 12, ["Verify BOM for YD100/YA100/YW100/YM100", "Audit YT100 origin gap", "CA signed % certificate", "GeM Q1 update"]),
    Certificate("gem_oem", "GeM OEM Panel", "Verified OEM Vendor Assessment", "GeM / RITES", "Compliance & EPR", 1.4, 3, 3, 10, ["Confirm Mumbai facility assessment", "Link 5-yr warranty SKUs", "Publish YT100/YM100 catalogs"]),
    Certificate("msme_udyam", "Udyam / DPIIT Startup", "EMD & Turnover Relaxation", "MoMSME / DPIIT", "Compliance & EPR", 0.2, 1, 5, 6, ["Attach DPIIT Startup cert in Cover-1", "Claim prior turnover/experience relaxation", "Activate EMD exemption"]),
    Certificate("ce_fcc_ul", "CE / FCC / UL Marks", "Safety & EMC Conformity", "Published on yurapc.com", "Compliance & EPR", 2.0, 4, 3, 4, ["Bundle LVD/EMC/FCC/UL reports per SKU", "Verify datasheet match"]),
    Certificate("epr_ewaste", "CPCB E-Waste EPR (Rules 2022)", "Active EPR Registration", "CPCB India", "Compliance & EPR", 2.2, 4, 5, 8, ["Upgrade E-Waste Rules 2016 policy page to Rules 2022 EPR cert", "Sign PRO recycler agreement", "Upload EPR number to NIC/AIIMS/GeM bids"]),
    Certificate("zed_gold", "MSME ZED (Bronze -> Gold)", "Upgrade from ZED Pledge", "Quality Council of India", "Quality & Mgmt", 1.5, 5, 3, 5, ["Complete self-assessment (currently pledged on yurapc.com)", "Desktop verification", "Earn bonus marks in PSU bids"]),
    Certificate("stqc", "STQC / CERT-In Lab", "Hardware & Firmware Security", "STQC / MeitY", "Cyber & Security", 11.5, 14, 2, 11, ["Prepare BIOS/UEFI SBOM for YD100 & YW100", "TPM 2.0 & secure boot test", "Obtain STQC report", "Unlock DRDO/Defence/Banking bids"]),
    Certificate("tco_epeat", "TCO 9.0 / EPEAT Gold", "Global Eco-Label IT Hardware", "TCO / GEC", "Green & Sustainability", 6.5, 11, 2, 7, ["Submit YM100 & YA100 IPS display units", "Ergonomics & material audit", "Unlock Green PSU bids with low competition"]),
    Certificate("rohs", "RoHS 3.0 (2011/65/EU)", "Hazardous Substance Restriction", "Published on yurapc.com", "Green & Sustainability", 1.8, 3, 3, 3, ["Keep IEC 62321 test reports ready", "Include in technical bid annexes"]),
    Certificate("energy_star", "BEE / Energy Star 8.0", "Power Efficiency Label", "BEE / EPA Lab", "Green & Sustainability", 2.0, 4, 2, 4, ["Maintain BEE mark validity for YD100/YA100/YM100", "Claim Green GeM score bonus"]),
]

SEED_TENDERS: list[Tender] = [
    Tender("tnd-01", "GEM/2026/B/6842910", "Supply & Installation of 4,200 All-in-One PCs (YA100 Fit)", "NIC, MeitY", "GeM", "All-in-One PCs", "Pan-India", 4200, 22.8, 45.6, 11, 45500, 65, 50, 20000, True, ["iso9001", "bis_crs", "mii_class1", "gem_oem", "epr_ewaste"], ["iso27001", "energy_star", "tco_epeat"], 49800, 55200, 93, 4, ["ya100", "aio", "all-in-one", "intel", "amd", "ips", "webcam", "make in india", "on-site"], ["HP India", "Dell India", "Lenovo India", "Acer India"], "CPCB E-Waste EPR (Rules 2022) strictly verified; DPIIT Startup may request turnover relaxation (Rs 55.5 Cr vs Rs 65 Cr)."),
    Tender("tnd-02", "GEM/2026/B/6839104", "3,200 Tower/SFF Desktops for Smart Labs (YD100 Fit)", "Kendriya Vidyalaya Sangathan", "GeM", "Desktops", "Pan-India", 3200, 12.6, 25.2, 6, 31800, 40, 50, 15000, True, ["iso9001", "bis_crs", "gem_oem", "mii_class1", "rohs"], ["iso14001", "energy_star", "tco_epeat"], 36800, 41200, 86, 6, ["yd100", "desktop", "tower", "sff", "intel", "amd", "bis", "rohs", "on-site", "warranty"], ["Acer India", "HP India", "RDP", "Lenovo India"], "HIGH FIT: Directly matches YD100 Make in India platform. Closing in 6 days!"),
    Tender("tnd-03", "CPPP/2026/AIIMS/304", "1,100 Clinical AIO Terminals + Cart Mounts (YA100 Fit)", "AIIMS Delhi & Regional Centres", "CPPP", "All-in-One PCs", "North", 1100, 5.9, 11.8, 8, 45500, 20, 50, 6000, True, ["iso9001", "bis_crs", "epr_ewaste", "rohs"], ["iso14001", "iso45001", "energy_star"], 51200, 56000, 82, 4, ["ya100", "aio", "all-in-one", "ips", "intel", "on-site", "rohs"], ["HP India", "Acer India", "Lenovo India"], "Active CPCB E-Waste EPR certificate required in Cover-1."),
    Tender("tnd-04", "GEM/2026/B/6890112", "2,800 IPS Monitors 21.5\" & 23.8\" (YM100 Direct Fit)", "Maharashtra PWD & e-Governance", "State e-Procure", "Monitors", "West", 2800, 3.6, 7.2, 10, 9400, 15, 50, 8000, True, ["iso9001", "bis_crs", "mii_class1", "gem_oem", "rohs"], ["energy_star", "tco_epeat", "zed_gold"], 11400, 13200, 88, 4, ["ym100", "monitor", "ips", "webcam", "make in india", "bis", "rohs"], ["LG India", "Samsung", "Acer India", "HP India"], "HOME-STATE WIN: Mumbai HQ logistics advantage + YM100 Make in India datasheet!"),
    Tender("tnd-05", "CPPP/2026/DRDO/1194", "85 Engineering & AI GPU Workstations (YW100 Fit)", "DRDO — ADA", "Defence", "Workstations", "South", 85, 3.1, 6.2, 16, 289000, 20, 45, 1000, True, ["iso9001", "bis_crs", "stqc"], ["iso27001", "iso45001", "mii_class1"], 338000, 378000, 90, 3, ["yw100", "workstation", "tool-less", "nvidia", "rtx", "make in india", "warranty"], ["Dell Precision", "HP Z", "Lenovo"], "YW100 RTX graphics matches spec; requires STQC security report for award."),
    Tender("tnd-06", "GEM/2026/B/6831755", "2,400 Thin Clients for Dial-112 Control Rooms", "UP Police (Home Dept.)", "State e-Procure", "Thin Clients", "North", 2400, 4.1, 8.2, 9, 13200, 18, 50, 12000, True, ["iso9001", "bis_crs", "gem_oem", "mii_class1"], ["iso14001", "energy_star", "iso20000"], 15800, 17900, 77, 4, ["thin client", "on-site", "warranty", "make in india", "bis"], ["VXL", "HCL", "RDP", "HP Thin"], "YURAPC ISO 20000-1 gives SLA advantage; finalize thin-client OEM SKU datasheet."),
    Tender("tnd-07", "MH/EDU/2026/TAB/409", "18,000 Educational Tablets (YT100 Gap Alert!)", "Maharashtra Samagra Shiksha", "State e-Procure", "Tablets", "West", 18000, 24.1, 48.2, 25, 10900, 60, 50, 30000, True, ["iso9001", "bis_crs", "mii_class1", "rohs"], ["epr_ewaste", "iso14001"], 12600, 14100, 84, 7, ["yt100", "yuratab", "tablet", "android", "ips", "bis", "warranty"], ["Samsung", "Lenovo", "Lava", "Acer"], "CRITICAL CATCH: yurapc.com notes YT100 datasheet does NOT state Make in India origin!"),
    Tender("tnd-08", "GEM/2026/B/6822091", "950 Desktops & 21.5\" Monitors (YD100 + YM100 Bundle)", "Surat Municipal Corporation", "State e-Procure", "Desktops", "West", 950, 3.8, 7.6, 3, 31800, 15, 50, 5000, True, ["iso9001", "bis_crs", "gem_oem", "mii_class1"], ["energy_star", "iso14001", "zed_gold"], 37400, 41800, 79, 5, ["yd100", "ym100", "desktop", "monitor", "intel", "bis", "make in india"], ["Acer", "HP", "RDP", "HCL"], "URGENT (3d left): Ideal Mumbai->Surat YD100 + YM100 combo; MSME EMD exempt."),
    Tender("tnd-09", "GEM/2026/B/6860228", "6,800 Commercial Desktops for Branches (YD100)", "State Bank of India (Corporate Centre)", "GeM", "Desktops", "Pan-India", 6800, 34.5, 69.0, 22, 41200, 100, 50, 40000, False, ["iso9001", "iso14001", "bis_crs", "mii_class1", "gem_oem", "iso27001"], ["iso20000", "stqc", "epr_ewaste", "tco_epeat"], 48200, 52800, 96, 5, ["yd100", "desktop", "intel", "amd", "make in india", "on-site", "warranty"], ["HP India", "Dell India", "Lenovo India", "Acer India"], "UPGRADE ALERT: Requires ISO 27001:2022 (site lists 2013) + DPIIT/JV for Rs 100 Cr turnover gate."),
    Tender("tnd-10", "IREPS/2026/SER/4401", "1,600 Zonal Booking Office Desktops (YD100 SFF)", "South Eastern Railway", "IREPS", "Desktops", "East", 1600, 6.4, 12.8, 19, 31800, 25, 50, 10000, True, ["iso9001", "bis_crs", "mii_class1", "rohs"], ["iso45001", "energy_star"], 37900, 41600, 72, 5, ["yd100", "sff", "desktop", "intel", "make in india", "rohs"], ["Acer", "HP", "RDP", "Lenovo"], "Allocate East regional logistics & ASP buffer."),
    Tender("tnd-11", "GEM/2026/B/6873002", "1,200 Green PSU AIO Desktops (TCO/EPEAT Mandate)", "NTPC Limited", "GeM", "All-in-One PCs", "Central", 1200, 6.8, 13.6, 32, 45500, 22, 50, 5000, True, ["iso9001", "iso14001", "bis_crs", "tco_epeat", "energy_star"], ["epr_ewaste", "iso27001", "iso45001"], 52800, 58500, 81, 3, ["ya100", "aio", "all-in-one", "ips", "bee", "warranty"], ["HP India", "Dell India", "Lenovo India"], "Requires TCO 9.0 / EPEAT Gold listing — unlocks low-competition PSU bid."),
    Tender("tnd-12", "GEM/2026/B/6884502", "210 CAD & Design Workstations (YW100 Direct Fit)", "IIT Bombay & Western Technical Institutes", "GeM", "Workstations", "West", 210, 6.9, 13.8, 15, 258000, 20, 50, 1500, True, ["iso9001", "iso14001", "bis_crs", "mii_class1", "rohs"], ["iso20000", "iso45001", "zed_gold"], 302000, 344000, 91, 3, ["yw100", "workstation", "tool-less", "nvidia", "rtx", "make in india", "on-site"], ["Dell Precision", "HP Z", "Lenovo ThinkStation"], "CROWN-JEWEL FIT: Mumbai campus, YW100 RTX config, high margin (16-20%), ISO 20000-1 bonus!"),
]
