"""Oil & gas process-safety knowledge base used by the scope engine.

Each concept: id -> dict
  label    : display name
  terms    : phrases that state the concept (English and Arabic, any case; plurals are handled by the matcher)
  abbr     : case-sensitive abbreviations / tags (e.g. 'MLA', 'KOD', 'VR-1')
  implies  : [(concept_id, reason)]   knowledge used for inference
Categories (prefix of the id): study, facility, equip, fluid, hazard, receptor, std, phase, loc.
"""

C = {}


def concept(cid, label, terms=(), abbr=(), implies=()):
    C[cid] = {'label': label, 'terms': list(terms), 'abbr': list(abbr), 'implies': list(implies)}


# ------------------------------------------------------------------------------------------------ studies
concept('study.qra', 'QRA - quantitative risk assessment',
        ['qra', 'quantitative risk assessment', 'quantitative risk analysis', 'quantified risk assessment',
         'individual risk', 'societal risk', 'risk to people', 'risk to personnel', 'loss of life', 'irpa', 'lsir', 'pll',
         'f-n curve', 'fn curve', 'تقييم المخاطر الكمي', 'تحليل المخاطر الكمي', 'دراسة المخاطر الكمية', 'المخاطر الكمية'])
concept('study.fera', 'FERA - fire and explosion risk assessment',
        ['fera', 'frea', 'fire and explosion risk', 'fire & explosion risk', 'fire and explosion assessment',
         'explosion risk assessment', 'fire risk assessment', 'exceedance', 'design accidental load', 'dal',
         'تقييم مخاطر الحريق والانفجار', 'مخاطر الحرائق والانفجارات', 'الحريق والانفجار', 'حرائق وانفجارات'])
concept('study.risk_generic', 'Risk studies (general wording)',
        ['risk studies', 'risk study', 'risk assessment', 'risk analysis', 'safety study', 'safety studies',
         'hse studies', 'loss prevention study', 'loss prevention studies', 'دراسة المخاطر', 'دراسات المخاطر',
         'تقييم المخاطر', 'دراسات السلامة', 'دراسة السلامة'],
        implies=[('study.qra', 'general "risk studies" for a hydrocarbon facility = QRA under EGPC-PSM-GL-008'),
                 ('study.fera', 'general "risk studies" for a hydrocarbon facility include FERA under EGPC-PSM-GL-009')])
concept('study.consequence', 'Consequence modelling',
        ['consequence modelling', 'consequence modeling', 'consequence analysis', 'consequence assessment',
         'hazard distances', 'effect distances', 'نمذجة العواقب', 'تحليل العواقب', 'مسافات التأثير'])
concept('study.alarp', 'ALARP demonstration',
        ['alarp', 'as low as reasonably practicable', 'cost benefit', 'cost-benefit', 'cba', 'icaf',
         'risk reduction measures', 'risk reduction', 'اقل ما يمكن عمليا', 'خفض المخاطر', 'تقليل المخاطر'])
concept('study.eer', 'EER assessment',
        ['eer', 'escape evacuation and rescue', 'escape, evacuation', 'escape route', 'escape routes', 'evacuation',
         'muster point', 'muster area', 'assembly point', 'temporary refuge', 'نقاط التجمع', 'نقطة التجمع',
         'طرق الهروب', 'الاخلاء', 'الإخلاء'])
concept('study.obra', 'Occupied building risk assessment',
        ['obra', 'occupied building', 'building risk', 'building siting', 'facility siting', 'api 752', 'api 753',
         'blast resistant', 'blast proof', 'تقييم مخاطر المباني', 'المباني المأهولة'],
        implies=[('receptor.building', 'occupied buildings are receptors')])
concept('study.fire_protection', 'PFP / AFP requirements',
        ['pfp', 'passive fire protection', 'afp', 'active fire protection', 'fireproofing', 'fire proofing',
         'deluge', 'water spray', 'firewater', 'fire water', 'الحماية من الحريق', 'الحماية السلبية', 'نظام اطفاء'],
        implies=[('study.fera', 'PFP/AFP requirements are derived from FERA exceedance (GL-009 8.8.2)')])
concept('study.fire_zones', 'Fire zones', ['fire zone', 'fire zones', 'fire zoning', 'مناطق الحريق'],
        implies=[('study.fera', 'fire zoning uses FERA results (GL-009 8.8.2.6)')])
concept('study.h2s_zoning', 'H2S zoning', ['h2s zoning', 'h2s zone', 'toxic zoning', 'مناطق h2s'],
        implies=[('hazard.toxic', 'H2S zoning = toxic dispersion')])
concept('study.vent', 'Vent / flare dispersion study',
        ['vent dispersion', 'cold vent', 'venting', 'blowdown dispersion', 'atmospheric vent', 'vent stack',
         'flare radiation', 'تشتت التنفيس', 'التنفيس'],
        implies=[('equip.vent', 'vent dispersion requires a vent source')])
concept('study.dispersion', 'Gas dispersion study',
        ['gas dispersion', 'dispersion study', 'dispersion modelling', 'dispersion modeling', 'cloud dispersion',
         'تشتت الغاز', 'دراسة التشتت'],
        implies=[('hazard.flash_fire', 'flammable dispersion results are flash fire envelopes')])

# ------------------------------------------------------------------------------------------------ facilities
concept('facility.pipeline', 'Pipeline',
        ['pipeline', 'pipe line', 'trunk line', 'trunkline', 'transmission line', 'export line', 'import line',
         'خط غاز', 'خط الغاز', 'خطوط الغاز', 'خط بترول', 'بايب لاين',
         'flowline', 'flow line', 'gas line', 'oil line', 'header', 'خط', 'خطوط', 'خط انابيب', 'خط أنابيب', 'خط الغاز',
         'خط غاز', 'خط البترول', 'خط زيت', 'ماسورة'],
        abbr=['PL'])
concept('facility.buried', 'Buried / HDD pipeline section',
        ['buried', 'underground', 'hdd', 'horizontal directional drilling', 'road crossing', 'river crossing',
         'canal crossing', 'مدفون', 'تحت الارض', 'تحت الأرض', 'تقاطع طريق', 'عبور'],
        implies=[('facility.pipeline', 'buried sections belong to a pipeline')])
concept('facility.plant', 'Process plant',
        ['plant', 'gas plant', 'processing plant', 'process facility', 'process facilities', 'treatment plant',
         'gas treatment', 'refinery', 'petrochemical', 'complex', 'مصنع', 'وحدة معالجة', 'معمل تكرير', 'مجمع'])
concept('facility.station', 'Station',
        ['compressor station', 'pumping station', 'pump station', 'metering station', 'pressure reducing station',
         'prs', 'regulating station', 'receiving facility', 'receiving facilities', 'gas receiving', 'terminal',
         'محطة', 'محطة ضغط', 'محطة قياس', 'محطة تخفيض ضغط', 'محطة استلام'])
concept('facility.jetty', 'Jetty / marine terminal',
        ['jetty', 'berth', 'marine terminal', 'port', 'harbour', 'harbor', 'fsru', 'fso', 'fpso', 'lng carrier',
         'tanker', 'ship', 'vessel berth', 'topside facilities', 'top side facilities', 'رصيف', 'ميناء', 'مرسى',
         'توب سايد', 'التوب سايد', 'الرصيف البحري',
         'سفينة', 'ناقلة'],
        abbr=['TSF', 'FSRU'])
concept('facility.storage', 'Storage facility',
        ['tank farm', 'storage terminal', 'storage facility', 'depot', 'مستودع', 'منطقة الخزانات', 'تخزين'],
        implies=[('fluid.liquid', 'storage facilities hold hydrocarbon liquids')])
concept('facility.wellsite', 'Well site / field',
        ['well', 'wells', 'wellhead', 'well head', 'christmas tree', 'xmas tree', 'well pad', 'field', 'gathering',
         'بئر', 'آبار', 'ابار', 'راس البئر', 'حقل'],
        implies=[('hazard.blowout', 'wells can blow out (IOGP 434-02)')])

# ------------------------------------------------------------------------------------------------ equipment
concept('equip.valve_room', 'Valve room / block valve station',
        ['valve room', 'valve station', 'block valve', 'sectionalizing valve', 'line valve', 'mlv',
         'غرفة محابس', 'غرف محابس', 'غرفة المحابس', 'غرف المحابس', 'محبس', 'محابس', 'غرفة صمامات', 'صمام'],
        abbr=['VR', 'BVS', 'MLV', 'SDV', 'ESDV', 'XV'])
concept('equip.loading_arm', 'Marine loading arm',
        ['loading arm', 'marine loading arm', 'unloading arm', 'ذراع تحميل', 'اذرع التحميل', 'أذرع التحميل',
         'ذراعين تحميل', 'ذراعي تحميل', 'اذرع تحميل', 'ذراع التحميل', 'لودنج ارم'],
        abbr=['MLA'], implies=[('facility.jetty', 'loading arms are on a jetty')])
concept('equip.pig_trap', 'Pig launcher / receiver',
        ['pig launcher', 'pig receiver', 'pig trap', 'scraper trap', 'launcher', 'receiver', 'لانشر', 'ريسيفر',
         'مطلق الكشط', 'مستقبل الكشط'], abbr=['PLR', 'PL-L', 'PL-R'])
concept('equip.compressor', 'Compressor', ['compressor', 'compression', 'booster', 'ضاغط', 'ضواغط', 'ضغط الغاز'],
        implies=[('hazard.vce', 'compressor houses / congested skids give explosion potential')])
concept('equip.pump', 'Pump', ['pump', 'pumps', 'طلمبة', 'طلمبات', 'مضخة', 'مضخات'])
concept('equip.separator', 'Separator / scrubber',
        ['separator', 'scrubber', 'knock out drum', 'knock-out drum', 'ko drum', 'kod', 'filter separator',
         'three phase separator', '3-phase separator', 'فاصل', 'فواصل', 'مرشح فاصل'],
        abbr=['KOD'], implies=[('fluid.liquid', 'separators and KO drums collect hydrocarbon liquids')])
concept('equip.slug_catcher', 'Slug catcher',
        ['slug catcher', 'slugcatcher', 'finger type slug catcher', 'سلج كاتشر'],
        implies=[('fluid.condensate', 'a slug catcher separates condensate from the gas')])
concept('equip.metering', 'Metering skid', ['metering skid', 'metering', 'meter run', 'ultrasonic meter', 'عداد',
                                            'عدادات', 'وحدة القياس'])
concept('equip.heater', 'Heater / furnace / boiler',
        ['heater', 'line heater', 'water bath heater', 'furnace', 'fired heater', 'boiler', 'سخان', 'غلاية', 'فرن'],
        implies=[('receptor.ignition', 'fired equipment is a continuous ignition source')])
concept('equip.flare', 'Flare', ['flare', 'flare stack', 'ground flare', 'شعلة', 'الشعلة', 'فلير'],
        implies=[('receptor.ignition', 'the flare is a continuous ignition source')])
concept('equip.vent', 'Vent', ['vent', 'vents', 'vent stack', 'cold vent', 'blowdown', 'تنفيس', 'فنت', 'مدخنة تنفيس'],
        implies=[('study.vent', 'vents require a vent dispersion assessment')])
concept('equip.tank', 'Storage tank',
        ['tank', 'tanks', 'storage tank', 'atmospheric tank', 'floating roof', 'fixed roof', 'خزان', 'خزانات'],
        implies=[('fluid.liquid', 'atmospheric tanks store hydrocarbon liquids'),
                 ('hazard.tank_fire', 'tank fires (rim seal / full surface) - IOGP 434-03')])
concept('equip.pressure_storage', 'Pressurised storage (sphere / bullet)',
        ['sphere', 'spheres', 'bullet', 'bullets', 'mounded bullet', 'pressure vessel storage', 'كرة', 'كرات تخزين',
         'خزان كروي'],
        implies=[('hazard.bleve', 'pressurised liquefied gas storage can BLEVE')])
concept('equip.heat_exchanger', 'Heat exchanger', ['heat exchanger', 'exchanger', 'air cooler', 'fin fan', 'مبادل حراري'])
concept('equip.amine', 'Amine / sweetening unit',
        ['amine', 'sweetening', 'acid gas removal', 'sru', 'sulphur recovery', 'sulfur recovery', 'وحدة الامين',
         'وحدة التحلية'], implies=[('fluid.sour', 'amine units handle H2S-rich acid gas')])
concept('equip.dehydration', 'Dehydration (TEG / mol sieve)', ['teg', 'glycol', 'dehydration', 'mol sieve',
                                                              'molecular sieve', 'نزع الرطوبة', 'جلايكول'])
concept('equip.regas', 'Regasification', ['regasification', 're-gasification', 'regas', 'vaporizer', 'vaporiser',
                                          'اعادة التغويز', 'إعادة التغويز', 'تغويز'],
        implies=[('fluid.lng', 'regasification handles LNG')])
concept('equip.loading_bay', 'Truck / rail loading',
        ['truck loading', 'loading bay', 'loading gantry', 'tanker loading', 'rail loading', 'محطة تعبئة',
         'تحميل الشاحنات'])

# ------------------------------------------------------------------------------------------------ fluids
concept('fluid.gas', 'Natural gas', ['natural gas', 'gas', 'methane', 'sales gas', 'dry gas', 'fuel gas', 'غاز',
                                     'الغاز', 'غاز طبيعي', 'ميثان'],
        implies=[('hazard.jet_fire', 'pressurised gas releases ignite as jet fires'),
                 ('hazard.flash_fire', 'delayed ignition of a gas cloud gives a flash fire'),
                 ('hazard.vce', 'delayed ignition in congested areas gives a vapour cloud explosion')])
concept('fluid.sour', 'Sour gas / H2S',
        ['sour gas', 'h2s', 'hydrogen sulfide', 'hydrogen sulphide', 'acid gas', 'كبريتيد الهيدروجين', 'غاز حامضي',
         'غاز حمضي'],
        implies=[('hazard.toxic', 'H2S is toxic'), ('fluid.gas', 'sour gas is a flammable gas')])
concept('fluid.condensate', 'Condensate / NGL',
        ['condensate', 'ngl', 'natural gas liquids', 'gas condensate', 'متكثفات', 'المتكثفات', 'كوندنسيت'],
        implies=[('fluid.liquid', 'condensate is a flammable liquid'),
                 ('hazard.vce', 'condensate vapour clouds are heavier and more explosive')])
concept('fluid.lpg', 'LPG / propane / butane',
        ['lpg', 'propane', 'butane', 'liquefied petroleum gas', 'بوتاجاز', 'غاز البوتاجاز', 'بروبان', 'بيوتان'],
        implies=[('hazard.bleve', 'pressurised LPG can BLEVE'), ('hazard.fireball', 'LPG BLEVE gives a fireball'),
                 ('fluid.liquid', 'LPG releases form pools'), ('hazard.vce', 'LPG clouds are dense and explosive'),
                 ('hazard.flash_fire', 'LPG vapour clouds give flash fires')])
concept('fluid.lng', 'LNG', ['lng', 'liquefied natural gas', 'غاز طبيعي مسال', 'غاز مسال'],
        implies=[('hazard.pool_fire', 'LNG spills form cryogenic pools that can burn'),
                 ('hazard.flash_fire', 'LNG vapour clouds give flash fires'), ('fluid.gas', 'LNG is natural gas')])
concept('fluid.crude', 'Crude oil', ['crude', 'crude oil', 'oil', 'زيت خام', 'الزيت الخام', 'خام', 'بترول خام'],
        implies=[('fluid.liquid', 'crude oil is a flammable liquid'), ('hazard.boilover', 'crude tank fires can boil over')])
concept('fluid.products', 'Refined products', ['gasoline', 'naphtha', 'diesel', 'kerosene', 'jet fuel', 'jet a-1',
                                               'mazut', 'fuel oil', 'بنزين', 'نافتا', 'سولار', 'ديزل', 'كيروسين', 'مازوت'],
        implies=[('fluid.liquid', 'refined products are flammable liquids')])
concept('fluid.hydrogen', 'Hydrogen', ['hydrogen', 'h2', 'هيدروجين'],
        implies=[('hazard.vce', 'hydrogen has a very high explosion severity'), ('hazard.jet_fire', 'hydrogen jet fires')])
concept('fluid.ammonia', 'Ammonia', ['ammonia', 'nh3', 'امونيا', 'أمونيا', 'نشادر'],
        implies=[('hazard.toxic', 'ammonia is toxic')])
concept('fluid.chlorine', 'Chlorine', ['chlorine', 'cl2', 'كلور'], implies=[('hazard.toxic', 'chlorine is toxic')])
concept('fluid.liquid', 'Flammable liquid',
        ['liquid', 'liquids', 'hydrocarbon liquid', 'two phase', 'two-phase', 'سائل', 'سوائل'],
        implies=[('hazard.pool_fire', 'liquid releases form pools that can burn')])

# ------------------------------------------------------------------------------------------------ hazards
concept('hazard.jet_fire', 'Jet fire', ['jet fire', 'jet fires', 'حريق نفاث', 'لهب نفاث'])
concept('hazard.flash_fire', 'Flash fire', ['flash fire', 'flammable cloud', 'flammable dispersion', 'lfl', 'ufl',
                                            'حريق وميضي', 'سحابة قابلة للاشتعال'])
concept('hazard.vce', 'Vapour cloud explosion', ['vce', 'vapour cloud explosion', 'vapor cloud explosion', 'explosion',
                                                 'overpressure', 'blast', 'انفجار', 'انفجارات', 'ضغط زائد', 'موجة انفجار'])
concept('hazard.pool_fire', 'Pool fire', ['pool fire', 'pool fires', 'bund fire', 'spill fire', 'حريق بركة', 'حريق بركي'])
concept('hazard.fireball', 'Fireball', ['fireball', 'fire ball', 'كرة نارية', 'كرة لهب'])
concept('hazard.bleve', 'BLEVE', ['bleve', 'boiling liquid expanding vapour', 'boiling liquid expanding vapor'],
        implies=[('hazard.fireball', 'a BLEVE of a flammable liquid ends in a fireball')])
concept('hazard.toxic', 'Toxic release', ['toxic', 'toxicity', 'idlh', 'erpg', 'aegl', 'probit toxic', 'سام', 'سمية',
                                          'غازات سامة'])
concept('hazard.tank_fire', 'Tank fire', ['rim seal fire', 'full surface fire', 'tank fire', 'حريق خزان'])
concept('hazard.boilover', 'Boilover', ['boilover', 'boil over', 'boil-over'])
concept('hazard.blowout', 'Well blowout', ['blowout', 'blow out', 'انفجار بئر', 'فوران'])
concept('hazard.smoke', 'Smoke', ['smoke', 'دخان'])

# ------------------------------------------------------------------------------------------------ receptors
concept('receptor.public', 'Members of the public',
        ['public', 'third party', 'third parties', 'offsite', 'off-site', 'community', 'communities', 'residents',
         'neighbours', 'neighbors', 'الجمهور', 'الأهالي', 'الاهالي', 'السكان', 'المجتمع', 'خارج الموقع', 'طرف ثالث'],
        implies=[('study.qra', 'risk to the public must be quantified (GL-008 Annex E)')])
concept('receptor.residential', 'Residential area',
        ['residential', 'village', 'villages', 'housing', 'houses', 'town', 'city', 'school', 'hospital', 'mosque',
         'church', 'منطقة سكنية', 'مناطق سكنية', 'قرية', 'قرى', 'مساكن', 'منازل', 'مدرسة', 'مستشفى', 'مسجد', 'مدينة'],
        implies=[('receptor.public', 'residents are members of the public')])
concept('receptor.road', 'Roads / railways',
        ['road', 'highway', 'motorway', 'railway', 'railroad', 'train', 'طريق', 'طرق', 'سكة حديد', 'قطار', 'الطريق السريع'],
        implies=[('receptor.public', 'road / rail users are members of the public')])
concept('receptor.neighbour_plant', 'Neighbouring facilities',
        ['neighbouring plant', 'neighboring plant', 'adjacent plant', 'existing facilities', 'existing plant',
         'المنشآت المجاورة', 'المصانع المجاورة', 'المنشات القائمة'])
concept('receptor.building', 'Occupied buildings',
        ['building', 'buildings', 'control room', 'control building', 'ccr', 'admin', 'administration', 'office',
         'offices', 'workshop', 'warehouse', 'substation', 'guard house', 'gate house', 'laboratory', 'lab',
         'مبنى', 'مباني', 'غرفة التحكم', 'غرفة تحكم', 'مبنى التحكم', 'مبنى إداري', 'مبنى اداري', 'ورشة', 'مخزن',
         'محطة كهرباء', 'غرفة الحراسة', 'معمل'],
        implies=[('study.obra', 'occupied buildings need building risk / exceedance checks')])
concept('receptor.control_building', 'Control building', ['control room', 'control building', 'ccr', 'غرفة التحكم',
                                                          'غرفة تحكم', 'مبنى التحكم'],
        implies=[('receptor.building', 'the control building is an occupied building')])
concept('receptor.accommodation', 'Accommodation',
        ['accommodation', 'camp', 'living quarters', 'dormitory', 'hotel', 'سكن', 'سكن العاملين', 'معسكر', 'استراحة'],
        implies=[('receptor.building', 'accommodation is an occupied building')])
concept('receptor.workers', 'Workers / operators',
        ['workers', 'operators', 'personnel', 'employees', 'staff', 'manning', 'shift', 'العاملين', 'العمال',
         'المشغلين', 'الموظفين', 'الأفراد', 'الافراد'])
concept('receptor.ignition', 'Ignition sources', ['ignition source', 'ignition sources', 'مصادر الاشتعال'])

# ------------------------------------------------------------------------------------------------ standards
concept('std.egpc', 'EGPC PSM guidelines', ['egpc', 'psm guideline', 'gl-008', 'gl-009', 'gl-010', 'egpc-psm',
                                            'الهيئة المصرية العامة للبترول', 'هيئة البترول'])
concept('std.api752', 'API RP 752 / 753', ['api 752', 'api rp 752', 'api 753', 'api rp 753'])
concept('std.api521', 'API 521', ['api 521', 'api std 521'])
concept('std.iogp', 'IOGP RADD 434', ['iogp', 'ogp', '434-01', '434-04', '434-06', '434-14', 'radd'])
concept('std.uk_hse', 'UK HSE', ['uk hse', 'hse uk', 'r2p2', 'reducing risks protecting people'])
concept('std.purple', 'TNO Purple Book', ['purple book', 'tno'])
concept('std.nfpa', 'NFPA', ['nfpa'])

# ------------------------------------------------------------------------------------------------ phases / location
concept('phase.feed', 'FEED / basic design', ['feed', 'front end engineering', 'front-end engineering', 'basic design',
                                              'concept', 'التصميم الأساسي'])
concept('phase.detailed', 'Detailed design', ['detailed design', 'detailed engineering', 'التصميم التفصيلي'])
concept('phase.existing', 'Existing / brownfield', ['existing', 'brownfield', 'in operation', 'operating facility',
                                                     'revalidation', 'update', 'قائم', 'قائمة', 'تحديث', 'تشغيل'])
concept('phase.new', 'New / greenfield', ['new', 'greenfield', 'proposed', 'جديد', 'جديدة', 'مقترح'])
concept('loc.onshore', 'Onshore', ['onshore', 'on-shore', 'land', 'بري', 'على البر'])
concept('loc.offshore', 'Offshore', ['offshore', 'platform', 'off-shore', 'subsea', 'بحري', 'منصة', 'منصات'],
        implies=[('hazard.smoke', 'offshore QRA includes smoke impairment')])

# ------------------------------------------------------------------------------------------------ helpers
CATEGORY_LABELS = {'study': 'Study components', 'facility': 'Facilities', 'equip': 'Equipment', 'fluid': 'Fluids',
                   'hazard': 'Hazards', 'receptor': 'Receptors', 'std': 'Standards', 'phase': 'Project phase',
                   'loc': 'Location'}

# Common tag abbreviations of SAFETI object names -> description (used to name sections / RRPs)
TAG_WORDS = {
    'MLA': 'Marine Loading Arm', 'VR': 'Valve Room', 'TSF': 'Top Side Facilities', 'KOD': 'Knock-Out Drum',
    'PL': 'Pipeline', 'MS': 'Metering Station', 'CS': 'Compressor Station', 'PRS': 'Pressure Reducing Station',
    'BVS': 'Block Valve Station', 'SDV': 'Shutdown Valve', 'ESDV': 'Emergency Shutdown Valve', 'HX': 'Heat Exchanger',
    'SEP': 'Separator', 'TK': 'Tank', 'FL': 'Flare', 'CR': 'Control Room', 'CCR': 'Central Control Room',
    'SS': 'Substation', 'LR': 'Pig Launcher', 'RR': 'Pig Receiver', 'GH': 'Guard House', 'IS': 'Isolatable Section',
}

# RRP / building name keywords -> building type and population
BUILDING_RULES = [
    (r'control|ccr\b', 'control building', 'worker'),
    (r'accommodation|camp|living|dorm|hotel|residence|سكن', 'accommodation', 'worker'),
    (r'village|residential|house|school|hospital|mosque|church|town|city|public|community|road|highway|rail|قرية|منازل',
     'public residential', 'public'),
]
