"""Topic, cue, noise and sport regex vocabulary used by ranker.py."""
from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# Topic taxonomy for news text (title + summary)
# ---------------------------------------------------------------------------
TOPIC_PRIORITY = [
    "Bihar Current Affairs",
    "Obituaries & Persons",
    "Awards & Honours",
    "Sports",
    "Appointments & Persons",
    "Schemes, Policies & Programmes",
    "Defence & Space",
    "Summits, IR & Organisations",
    "Science, Tech & Health",
    "Environment & Climate",
    "Economy, Budget & Reports",
    "Books, Days & Themes",
    "Elections & Polity",
    "National / Polity / Governance",
]

_TOPIC_PATTERN_SRC = {
    "Bihar Current Affairs": (
        r"\b(bihar|patna|nitish|tejashwi|samrat choudhary|jdu|rjd|ljp|vikassheel|bihar diwas|chhath|sonepur|"
        r"rajgir|nalanda|bodh gaya|gaya|bhagalpur|muzaffarpur|darbhanga|bseb|bihar police|bihar ssc|bihar government|"
        r"biharsharif|buxar|sasaram|champaran|madhubani|sikki|tirhut|magadh|mithila|kosi|bihar board|bihar assembly|"
        r"bihar cabinet|bihar budget|bihar scheme|bihar yojana|jeevika|jivika|bpsc|bssc|bihar cce|bihar teacher|"
        r"bihar staff selection|bihar vidhan sabha|bihar police|bihar congress|bihar bjp|bihar minister)\b"
    ),
    "Obituaries & Persons": (
        r"\b(passed away|passes away|passed on|died|dies|death of|obituary|tributes|condoled|bereaved|demise of|"
        r"his demise|her demise|last rites|condolence)\b"
    ),
    "Awards & Honours": (
        r"\b(award|awards|awarded|awardee|padma|bharat ratna|nobel|oscar|academy award|dadasaheb|jnanpith|"
        r"sahitya akademi|filmfare|arjuna award|dronacharya|khel ratna|ranji|booker|pulitzer|magsaysay|turing|"
        r"abel prize|bhatnagar|borlaug|grammy|emmy|nari shakti|shaurya chakra|ashoka chakra|vir chakra|"
        r"param vir chakra|honorary|honoured|honored|conferred|prize|puraskar|samman|vibhushan|bhushan|ratna|"
        r"fellowship|medal of honour|order of merit|knighthood|honoris causa|laureate|wins? the .{0,40}(award|prize|honour))\b"
    ),
    "Sports": (
        r"\b(cricket|cricketer|cricketers|football|footballer|footballers|hockey|badminton|tennis|kabaddi|athletics|"
        r"athlete|athletes|olympic|olympics|asian games|commonwealth games|cwg|world cup|championship|championships|"
        r"tournament|grand slam|wimbledon|us open|australian open|french open|ipl|wpl|ranji trophy|duleep trophy|"
        r"santosh trophy|durand cup|isl|pro kabaddi|khelo india|saff|asia cup|t20i|t20 world cup|odi|test match|"
        r"medal|gold medal|silver medal|bronze medal|medals tally|trophy|shuttler|shuttlers|wrestler|wrestlers|boxer|"
        r"boxers|grandmaster|chess|formula 1|formula one|formula e|grand prix|fifa|bcci|icc women|icc men|"
        r"icc cricket|world test championship|la liga|premier league|champions league|copa|uefa|miss world|"
        r"miss universe|miss india|miss asia|crowned|national games|olympic games|world championships|wicket|batting|"
        r"bowler|batsman|century|half-century|man of the match|man of the series|orange cap|purple cap|weightlifter|"
        r"lifter|javelin throw|high jump|long jump|hurdles|steeplechase|freestyle|medal tally|wrestling|weightlifting|"
        r"para-athlete|paralympic|wrestler|shooter|archery|boxing|badminton|squash|table tennis|volleyball|basketball|"
        r"kho kho|kabaddi|chess olympiad|fide|candidates tournament|test series|odi series|t20 series)\b"
    ),
    "Appointments & Persons": (
        r"\b(appointed|appoints|appointed as|appointed to|reappointed|elected|re-elected|takes oath|took oath|"
        r"assumed charge|assumed office|assumes office|sworn in|swears in|resigned|resigns|steps down|stepped down|"
        r"named as|became the|becomes the|new chief|new ceo|new chairman|new director|new governor|new chief minister|"
        r"new president|new vice chancellor|new speaker|ambassador|envoy|secretary general|ceo|chairperson|chairman|"
        r"managing director|director general|deputy chief minister|lieutenant governor|chief minister|chief justice|"
        r"took charge|took over|takes charge|takes over|elected as|re-elected as|succeeds|succeeded|"
        r"appointed chairperson|appointed chief|appointed director|appointed secretary|election of .{0,30}president)\b"
    ),
    "Schemes, Policies & Programmes": (
        r"\b(yojana|scheme|abhiyan|portal|programme|program|initiative|fellowship|scholarship|policy|policies|"
        r"ordinance|cabinet approves|cabinet clears|cabinet okays|government launches|govt launches|"
        r"launches .{0,30}(scheme|mission|portal|programme)|approved .{0,30}scheme)\b"
    ),
    "Defence & Space": (
        r"\b(isro|drdo|chandrayaan|gaganyaan|aditya-l1|aditya l1|mangalyaan|pslv|gslv|lvm3|sslv|satellite|rocket|"
        r"launch vehicle|space station|brahmos|akash|prithvi|agni-?\d|agni-?v|agni prime|tejas|rafale|ins |"
        r"aircraft carrier|submarine|missile|defence|defense|indian army|indian navy|indian air force|hypersonic|"
        r"ballistic|artemis|james webb|perseverance|spacex|nasa|vikram|pragyan|sriharikota|satish dhawan|navic|"
        r"xposat|shukrayaan|mission shakti|anti-satellite|nisar|human spaceflight|gaganyatri|orbiter|lander|rover|"
        r"launchpad|launch pad|reusable launch|test vehicle|fighter jet|helicopter|warship|destroyer|frigate|"
        r"corvette|tank|artillery|howitzer|rifle|ak-203|rocket force|cds|chief of defence|bmd|sam|icbm|"
        r"cruise missile|drone|uav|navy|army|air force|military|warfare|airstrike|ceasefire|border|loc|"
        r"defence ministry|defence corridor|armed forces|paramilitary|crpf|bsf|itbp|assam rifles|nsg)\b"
    ),
    "Summits, IR & Organisations": (
        r"\b(g20|g-20|brics|sco|quad|cop\d*|g7|g8|oecd|opec|nato|summit|asean summit|sco summit|g7 summit|"
        r"cop summit|chairmanship|presidency of the|sherpa|communique|declaration|joint statement|joint military exercise|"
        r"military exercise|bilateral|state visit|official visit|foreign minister|foreign secretary|external affairs minister|"
        r"prime minister's visit|modi visited|modi's visit|un general assembly|unga session|unhrc|security council|"
        r"world economic forum|wef|davos|raisina|bimstec|saarc|asean|african union|new development bank|asian development bank|"
        r"ndb|adb|i2u2|imec|indian ocean rim|global south|voice of global south|wto ministerial|ministerial conference|"
        r"g20 sherpa|india's g20|g20 presidency|g20 new delhi|au summit|mou|memorandum of understanding|"
        r"agreement|treaty|delegation|diplomatic|embassy|consulate|visa|united nations|unsc|unga|unesco|unicef|"
        r"world health organization|wto|imf|world bank|commonwealth|european union|eu |free trade agreement|fta)\b"
    ),
    "Science, Tech & Health": (
        r"\b(artificial intelligence|ai|5g|6g|semiconductor|quantum|blockchain|cryptocurrency|bitcoin|digital rupee|"
        r"cbdc|vaccine|covid|corona|omicron|covaxin|covishield|mrna|genome|gene editing|crispr|drone|robotics|"
        r"chatgpt|metaverse|green hydrogen|electric vehicle|semicon|large language model|deepfake|nanotechnology|"
        r"biotechnology|stem cell|gene therapy|monkeypox|mpox|nipah|zika|machine learning|robotic|satellite|"
        r"chips?|chip manufacturing|supercomputer|high-performance computing|hpc|cloud|data centre|data center|"
        r"cyber|malware|ransomware|hacking|hack|quantum computer|fusion|hydrogen fuel|fuel cell|battery|solar cell|"
        r"perovskite|graphene|antibiotic|antimicrobial|amr|clinical trial|vaccination|immunisation|immunization|"
        r"obesity|diabetes|cancer|alzheimer|dengue|malaria|tuberculosis|hepatitis|flu|influenza|hiv|aids|organoid|"
        r"cloning|health|hospital|icmr|aiims|disease|outbreak|virus|bacteria|medical|medicine|drug|treatment|"
        r"surgery|transplant|nutrition|anaemia|anemia|research|study finds|scientists|researchers|isro|drdo|"
        r"niti aayog|iit|iim|nisar|tech|technology|digital|internet|smartphone|electronics|telecom|spectrum)\b"
    ),
    "Environment & Climate": (
        r"\b(climate change|climate|global warming|cop\d*|unfccc|ipcc|carbon|net zero|net-zero|emission|emissions|"
        r"biodiversity|wildlife|vulture|cheetah|leopard|wetland|ramsar|biosphere|pollution|air quality|renewable|"
        r"green hydrogen|electric vehicle|ozone|deforestation|glacier|sea level|ecosystem|conservation|project tiger|"
        r"project elephant|project cheetah|blue flag|eco-label|ecolabel|carbon neutrality|green cover|forest cover|"
        r"tiger reserve|national park|sanctuary|ramsar site|green credit|green energy|solar park|wind energy|"
        r"river rejuvenation|single-use plastic|e-waste|cpcb|ngt|tiger|elephant|rhino|lion|forest|flood|cyclone|"
        r"heatwave|heat wave|monsoon|rainfall|wildfire|earthquake|landslide|glacier|renewable energy|solar|wind power|"
        r"nuclear power|green energy|conservation)\b"
    ),
    "Economy, Budget & Reports": (
        r"\b(union budget|budget|economic survey|repo rate|reverse repo|monetary policy|gst council|gst|"
        r"disinvestment|ipo|nifty|sensex|fdi|fiscal deficit|current account deficit|cpi|wpi|human development index|"
        r"hdi|ease of doing business|global innovation|hunger index|happiness index|gender gap|"
        r"global competitiveness|ease of living|periodic labour force|plfs|index|indices|report|survey|ranking|"
        r"rankings|ranked|census|national income|per capita|upi|unified payments|digital payment|startup|unicorn|"
        r"sebi|rbi|reserve bank|inflation|gdp|gva|world bank|imf|niti aayog|finance commission|fiscal policy|tax|"
        r"taxation|income tax|gst collection|rupee|forex|foreign exchange|bond|bonds|mutual fund|stock market|"
        r"shares|credit rating|loan|credit|subsidy|export|import|trade deficit|trade surplus|merchandise|"
        r"services export|poverty|multidimensional poverty|world inequality|global wealth|billionaire|wealth|"
        r"national sample survey|nsso|monetary|fiscal|banking|bank|insurance|pension|nps|ups|epf|epfo|ppf|"
        r"small savings|treasury|bill|yield|g-sec|masala bond|green bond|sovereign green|food grain|foodgrain|"
        r"horticulture|milk production|fish production|agricultural production|kharif|rabi|crop production|livestock|"
        r"investment|tariff|trade|market|growth|manufacturing|services sector|unemployment|employment)\b"
    ),
    "Books, Days & Themes": (
        r"\b(book|autobiography|biography|written by|authored|penned|novel|memoir|author|theme|day|divas|diwas|"
        r"jayanti|festival|utsav|mahotsav|mela|fair|tribute|paid homage|unveiled the statue|statue of|memorial|"
        r"stamp|coin|commemorat|observed|celebrated|anniversary|edition|summit theme|international day|world day)\b"
    ),
    "Elections & Polity": (
        r"\b(election|elections|bypoll|by-election|bye-election|bye-elections|by-elections|assembly election|"
        r"assembly polls|general election|lok sabha polls|vidhan sabha election|election results|voter turnout|"
        r"re-poll|repoll|model code of conduct|exit poll|opinion poll|electoral bond|election commission|"
        r"election commissioner|chief electoral|votes|polling|ballot|voter|campaign)\b"
    ),
    "National / Polity / Governance": (
        r"\b(parliament|lok sabha|rajya sabha|supreme court|high court|bill|act|amendment|ordinance|judgment|"
        r"judgement|verdict|president|prime minister|cabinet|ministry|commission|governor|chief minister|policy|"
        r"law|constitution|article|government|governance|reform|committee|tribunal|scheme|welfare|"
        r"protest|strike|bandh|curfew|section 144|sedition|uapa|nrc|caa|uniform civil code|ucc|women's reservation|"
        r"delimitation|electoral|panchayat|municipal|budget session|monsoon session|winter session|"
        r"rajya sabha|lok sabha|speaker|opposition|ruling party|coalition|alliance|manifesto|pledge)\b"
    ),
}

TOPIC_RX = {k: re.compile(v, re.I) for k, v in _TOPIC_PATTERN_SRC.items()}

# ---------------------------------------------------------------------------
# Cue, noise, and bonus regexes
# ---------------------------------------------------------------------------
CUE_RULES = [
    ("won / winner / awarded", re.compile(r"\b(won|wins|winner|winners|awarded|conferred|bagged|clinch(?:ed)?|lifted the (trophy|crown|title)|retained the|defeated|beats|medal)\b", re.I), 3.0),
    ("appointed / elected / resigned", re.compile(r"\b(appointed|appoints|elected|re-elected|took oath|sworn in|assumed charge|assumed office|resigned|resigns|named as|elected as|succeeds|took over)\b", re.I), 3.0),
    ("launched / approved / unveiled", re.compile(r"\b(launched|launches|inaugurated|inaugurates|unveiled|unveils|approved|approves|cleared|sanctioned|dedicated|commissioned|flagged off|notified)\b", re.I), 2.0),
    ("scheme / mission / yojana", re.compile(r"\b(scheme|yojana|mission|initiative|programme|abhiyan|portal)\b", re.I), 2.0),
    ("report / index / survey / ranking", re.compile(r"\b(report|index|survey|ranking|ranked|census)\b", re.I), 2.0),
    ("first / largest / highest", re.compile(r"\b(first|largest|highest|longest|oldest|biggest|tallest|smallest)\b", re.I), 2.0),
    ("summit / MoU / treaty", re.compile(r"\b(summit|conference|mou|memorandum|agreement|treaty|bilateral|delegation|joint exercise)\b", re.I), 2.0),
    ("bill / act / verdict / court", re.compile(r"\b(bill|act|amendment|ordinance|verdict|judgment|judgement|supreme court|high court|parliament)\b", re.I), 2.0),
    ("defence / space", re.compile(r"\b(isro|drdo|missile|satellite|rocket|launch vehicle|chandrayaan|gaganyaan|aditya|navy|army|air force|warship|submarine|exercise|defence|defense)\b", re.I), 2.0),
    ("election / poll", re.compile(r"\b(election|bypoll|by-election|assembly poll|voter|ballot|eci)\b", re.I), 2.0),
    ("bihar focus", re.compile(r"\b(bihar|patna|bpsc|bssc|nitish|tejashwi|samrat choudhary|bihar cabinet|bihar budget)\b", re.I), 4.0),
    ("died / passes away", re.compile(r"\b(passes away|passed away|dies|died|death of|tributes|condolence|obituary)\b", re.I), 1.0),
    ("health / outbreak", re.compile(r"\b(outbreak|vaccine|virus|disease|cancer|diabetes|health|hospital|icmr|aiims|who)\b", re.I), 1.0),
]

NOISE_CRIME_HARD = re.compile(
    r"\b(murder|murdered|killed|killing|rape|gangrape|gang-rape|stabbed|shot dead|shot at|gunfire|firing|loot(?:ed)?|"
    r"robbery|dacoity|smuggler|smuggling|seized|arrested|arrest|fir|accident|crash|collision|road accident|suicide|"
    r"abduct|kidnap|attempt to murder|convict(?:ed)?|sentenced|jail|prison|riot|riots|stone pelting|encounter|"
    r"body found|bodies recovered|death toll|charred|drowned|hacked to death|gang war|shooter|assailant|"
    r"domestic dispute|dowry|trafficking|prostitution|gambling|lottery|cheating|fraud|scam)\b",
    re.I,
)
NOISE_CRIME_SOFT = re.compile(r"\b(police|clash(?:es)?|protest(?:ers)?|protest|curfew|firing|encounter|detained|custody)\b", re.I)
NOISE_ENTERTAINMENT = re.compile(
    r"\b(box office|film review|movie review|teaser|trailer|web series|bigg boss|bollywood|hollywood|actress|actor|"
    r"singer|song|album|viral video|photos|photoshoot|fashion|horoscope|recipe|lifestyle|relationship|wedding|"
    r"birthday|pregnant|girlfriend|boyfriend|affair|divorce|bigg boss|reality show|ott|netflix|prime video|"
    r"music video|celebrity|instagram|instagram post|troll(?:s|ed)?|red carpet|award show)\b",
    re.I,
)
NOISE_RHETORIC = re.compile(
    r"\b(slams|hits out|mocks|taunts|takes (?:a )?dig|war of words|blames|criticises|criticizes|opposition|"
    r"ruling party|rally|roadshow|slogan|poster war|sparks row|row over|controversy|controversial remark|"
    r"remarks|reacts|reaction|rebel|rebellion|defection|seat-sharing|seat sharing|alliance|mud-slinging|"
    r"calls? for|called for|urges?|urged|warns?|warned|threatens?|threatened|demands?|demanded|"
    r"corner (?:the )?govt|corner government|gherao|walkout|boycott|disrupt(?:s|ed)?|stall(?:s|ed)?|"
    r"targets|attacks (?:pm|modi|rahul|gandhi|bjp|congress|government|opposition))\b",
    re.I,
)
NOISE_COURT_PROCEDURE = re.compile(
    r"\b(adjourn(?:s|ed)?|postpon(?:es?|ed)|defer(?:s|red)?|reserve(?:s|d)? (?:the )?verdict|"
    r"lists? (?:the )?matter|contempt (?:notice|notices|petition|proceedings)|issues? notices?|"
    r"bail|anticipatory bail|sessions court|district court|trial court|magistrate|"
    r"cbi (?:fir|case)|fir against|plea (?:seeking|challenging|in)|petition (?:seeking|challenging|in)|"
    r"challenges? (?:the )?(?:order|verdict|suspension|appointment)|challenged (?:the )?(?:order|verdict|suspension))\b",
    re.I,
)
NOISE_US_LOCAL = re.compile(
    r"\b(Arkansas|Alabama|Alaska|Arizona|California|Colorado|Connecticut|Delaware|Florida|Hawaii|Idaho|Illinois|"
    r"Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|"
    r"Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|"
    r"Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|"
    r"Virginia|West Virginia|Wisconsin|Wyoming|NYPD|sheriff|county (?:judge|prosecutor)|US district (?:court|judge)|"
    r"state (?:senate|assembly|legislature))\b",
    re.I,
)
NOISE_LIVE = re.compile(r"\b(live updates?|live blog|live: |highlights|as it happened|megathread|live coverage|watch live)\b", re.I)
NOISE_LISTICLE = re.compile(
    r"\b(top \d+|best \d+|things to know|how to|tips|guide|price|review|offers?|deal|sale|"
    r"photos?|video|videos|watch:|in pics|in pictures|explained: what|why is|what is|"
    r"history of|interesting facts|unknown facts|amazing facts)\b",
    re.I,
)
NOISE_OPINION = re.compile(r"\b(opinion|editorial|column|op-ed|commentary|perspective|analysis:)\b", re.I)
NOISE_ENT_FLUFF = re.compile(
    r"\b(red carpet|photos?|photoshoot|wedding|birthday|pregnant|bigg boss|reality show|instagram|teaser|trailer|"
    r"song|album|box office|film review|movie review|viral video|fashion|horoscope|recipe|lifestyle|relationship|"
    r"girlfriend|boyfriend|affair|divorce|troll(?:s|ed)?|award show|ott|netflix|prime video|web series|"
    r"music video)\b",
    re.I,
)
NOISE_CORPORATE = re.compile(
    r"\b(partners? with|partnered with|collaborat(?:es?|ion) with|title sponsor|sponsorship deal|sponsors?|sponsored|"
    r"quarterly results|Q[1-4] (?:results|earnings)|net profit|revenue (?:jumps?|rises?|falls?|grows?)|"
    r"profit (?:jumps?|rises?|falls?|grows?)|shares? (?:rise|fall|jump|slump|climb|tumble)|"
    r"stock (?:rises?|falls?|jumps?)|market cap|valuation|funding round|"
    r"raises? (?:rs\.?|₹|\$|usd)?\s?[\d,.]+\s?(?:crore|million|billion)|acquires?|acquisition of|"
    r"ipo (?:price|listing)|lists on (?:nse|bse)|board approves|dividend|buyback|stake (?:sale|purchase)|"
    r"merger|layoffs?|jobs? cut)\b",
    re.I,
)
NOISE_SPORT_LIVE = re.compile(
    r"\b(vs\.?|versus)\b.*\b(day \d|stumps|lunch|tea|trail|lead by|posts?|bowled out|stead(?:y|ies|ied)|"
    r"at close|batting|bowling|all out|score|scoring|session|highlights|live)\b",
    re.I,
)

# Hard-result / announcement vocabulary for sport (an exam fact, not a preview).
SPORT_RESULT = re.compile(
    r"\b(won(?!['’])|wins|beat|beats|beaten|defeated|defeats|lost|loses|clinch(?:ed|es)?|lift(?:ed|s)?|"
    r"retain(?:ed|s)?|regain(?:ed|s)?|crowned|qualif(?:y|ies|ied)|secur(?:ed|es)|enter(?:ed|s)?|"
    r"reach(?:ed|es)?|advanc(?:ed|es)?|storm(?:ed|s)?|thrash(?:ed|es)?|crush(?:ed|es)?|rout(?:ed|es)?|"
    r"outclass(?:ed|es)?|stun(?:ned|s)?|held|drawn?|tied?|medals?|gold|silver|bronze|champions?|winners?|"
    r"runner-up|troph(?:y|ies)|titles?|records?|adds?|added|includ(?:es?|ed)|to host|hosting|"
    r"announc(?:ed|es)|unveil(?:ed|s)|nam(?:ed|es)|appoint(?:ed|s)|elect(?:ed|s)|sign(?:ed|s)|"
    r"releas(?:ed|es)|launch(?:ed|es)|flagged off|schedul(?:ed|es)|reschedul(?:ed|es)|shift(?:ed|s)|mov(?:ed|es)|"
    r"ban(?:ned|s)?|suspend(?:ed|s)?|fin(?:ed|es)|slapp(?:ed|s)|clear(?:ed|s)|approv(?:ed|es)|sanction(?:ed|s)|"
    r"withdrawn|withdraws|pulled out|eliminat(?:ed|es)|knocked out|retir(?:ed|es)|dismiss(?:ed|es)|scor(?:ed|es)|"
    r"century|half-century|hat-trick|five-wicket)\b",
    re.I,
)
SPORT_PREVIEW = re.compile(
    r"\b(praises?|praised|lauds?|lauded|hails?|hailed|backs?|backed|defends?|defended|slams?|slammed|"
    r"blasts?|blasted|reacts?|reacted|opens up|opened up|explains?|explained|reveals?|revealed|ahead of|"
    r"preview|probable|playing xi|predicted|prediction|opportunity|awaits?|looks? forward|aims?|eyes?|"
    r"targets?|confident|hopes?|expects?|set to|poised to|masterclass|lights up|lit up|feel|feels|"
    r"reckons?|believes?|says|said|waiting|waits?|chase|chasing|hunt|hunting|dream|dreams|"
    r"battle|war|race|rivalry|vs\.?|versus|why|how|can|should|will|decider)\b",
    re.I,
)
