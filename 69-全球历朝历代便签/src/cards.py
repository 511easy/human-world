"""卡片清单：全球历朝历代，一卡一政权。

**这份文件是全片唯一的"内容源"。** 每张卡必须带三样东西：

1. `src` + `quote` —— 一条**逐字**出自项目原文的句子。`check.py` 会打开
   `src` 那个文件，断言 `quote` 真的在里面。改一个字就报错。
   这是硬规则第 5 条（报告必须可核对）在内容层的落实：
   **不许把"我记得书里这么说"写成引文。**
2. `map_year` + `map_names` —— 点亮哪一年的哪几块多边形。名字必须真出现在
   那一年的快照里，`check.py` 同样断言。
3. `year` —— 卡片正面显示的年代文字。

`quote` 里可以有 `**`，取用时由 `plain()` 去掉。原文用的是半角 , 和 ;，
这里照抄，不要"美化"成全角 —— 那样断言会失败，而且那才是真的改字。

关于地图：`map_year` 是**快照年份**，不是卡片的年代。两者不一致时
（例如汉谟拉比是前 1792，而快照只有前 1500），卡片上会照实写快照年份，
并且地图下永远有一行 `位置示意` —— 因为 historical-basemaps 自己就说
这些边界是 work in progress。
"""

# 章节：用于片头片尾的目录页，也用于 `--chapter` 只渲一章
CHAPTERS = [
    ('壹', '起源', '前 3500 — 前 1200', '文字先记账，才记诗'),
    ('贰', '轴心与帝国', '前 800 — 公元 200', '四个地方同时开始讲道理'),
    ('叁', '宗教帝国', '200 — 800', '四种"用文化重建政治"'),
    ('肆', '三洲并立', '800 — 1200', '钱、法、海，三条新路'),
    ('伍', '打碎与重组', '1200 — 1400', '草原、瘟疫、白银之前'),
    ('陆', '白银与火器', '1400 — 1600', '世界第一次被连成一张网'),
    ('柒', '财政与工业', '1600 — 1800', '借钱的能力，比收税的能力更硬'),
    ('捌', '大分流', '1800 — 1914', '分流不在机器，在制度'),
]

# 每张卡：
#   key        唯一标识
#   ch         章节号（0 起）
#   tag        左上那一行小字：文明线 · 政权
#   year       显示的年代
#   title      1–2 行主标题
#   accent     朱/金那一行（一句话的"钉子"）
#   note       机制说明，≤ 46 字，自动折行
#   src/quote  原文出处与逐字引句
#   map_year / map_names  点亮哪一块
CARDS = [
    # ---------------------------------------------------------- 壹 起源
    dict(key='cuneiform', ch=0, tag='两河 · 乌鲁克', year='约前 3500',
         title=['文字的第一用途', '是记账'],
         accent='不是诗歌。',
         note='乌鲁克的泥板记的是口粮、牲畜、工时。诗是后来又过了一千年才有的事。',
         src='39-世界文明纪年/01-两河与埃及.md',
         quote='文字的第一用途是记账,不是诗歌',
         map_year=-3000, map_names=['Ur']),

    dict(key='narmar', ch=0, tag='埃及 · 早王朝', year='约前 3100',
         title=['上下埃及合成一个', '国家'],
         accent='那尔迈调色板上，他戴着两顶王冠。',
         note='统一不是一次战役，是一套"两套制度并行"的安排：两个国库、两种度量。',
         src='39-世界文明纪年/01-两河与埃及.md',
         quote='那尔迈(美尼斯)统一上下埃及',
         map_year=-3000, map_names=['Egypt']),

    dict(key='giza', ch=0, tag='埃及 · 古王国', year='约前 2560',
         title=['金字塔不是浪费', '是国家能力'],
         accent='能管两万人吃二十年饭的政权，也能修堤、征粮、打仗。',
         note='奇观往往是治理能力的副产品。传统"十万奴隶"说已被吉萨工人村考古推翻。',
         src='39-世界文明纪年/01-两河与埃及.md',
         quote='金字塔不是"迷信的浪费",它是"国家能力的展示与训练"',
         map_year=-3000, map_names=['Egypt']),

    dict(key='indus', ch=0, tag='印度河 · 摩亨佐达罗', year='约前 2600',
         title=['全国砖块同尺寸', '却没有王陵'],
         accent='有下水道，没有金字塔。',
         note='高水平的组织能力不一定需要集中权力 —— 只要共同体有共同的度量与规范。',
         src='39-世界文明纪年/04-印度次大陆.md',
         quote='砖块尺寸全国统一',
         map_year=-2000, map_names=['Indus valley civilization']),

    dict(key='hammurabi', ch=0, tag='巴比伦 · 古巴比伦', year='约前 1750',
         title=['同罪不同罚', '被刻在石头上'],
         accent='法律的单位不是"人"，是"人的等级"。',
         note='282 条。贵族伤贵族以眼还眼，伤平民赔钱了事，伤奴隶赔其主人。',
         src='39-世界文明纪年/01-两河与埃及.md',
         quote='法律的单位不是"人",是"人的等级"',
         map_year=-1500, map_names=['Babylonia']),

    dict(key='kadesh', ch=0, tag='埃及 · 新王国', year='约前 1259',
         title=['现存最早的', '成文和约'],
         accent='卡迭石其实是平手，被拉美西斯刻成了大胜。',
         note='条约文本留到今天，联合国总部有复制件。宣传战比战争本身活得久。',
         src='39-世界文明纪年/01-两河与埃及.md',
         quote='人类现存最早的成文和平条约',
         map_year=-1500, map_names=['Egypt', 'Hittites']),

    dict(key='akhenaten', ch=0, tag='埃及 · 新王国', year='前 1353 — 前 1336',
         title=['最早的一神教实验', '之一'],
         accent='他死后，名字被从石头上凿掉。',
         note='"记忆抹除"是古埃及最重的刑罚：不是杀你，是让后人查不到你。',
         src='39-世界文明纪年/01-两河与埃及.md',
         quote='他死后被"记忆抹除"',
         map_year=-1500, map_names=['Egypt']),

    dict(key='cuneiform_dies', ch=0, tag='两河 · 帕提亚', year='约 75',
         title=['一种用了三千年的文字', '静悄悄地死了'],
         accent='不是被烧掉，是没人再写了。',
         note='文明死亡要三件事同时发生：写字的人没了、用它的政权没了、新通用语不需要它。',
         src='39-世界文明纪年/01-两河与埃及.md',
         quote='一种使用了三千年的文字,静悄悄地死了',
         map_year=100, map_names=['Parthian Empire']),

    dict(key='olmec', ch=0, tag='中美洲 · 奥尔梅克', year='前 1200 — 前 400',
         title=['十七颗玄武岩脑袋', '没有身子'],
         accent='石头来自 60–100 公里外的山里。',
         note='要木橇、绳索、运河、数百人力 —— 这是美洲最早的一次"大工程动员"。',
         src='45-被遗漏的世界/05-中美洲-奥尔梅克与特奥蒂瓦坎.md',
         quote='共发现 17 座',
         map_year=-1000, map_names=['Olmec']),

    dict(key='kush', ch=0, tag='非洲 · 库施', year='约前 2500 — 公元 350',
         title=['金字塔数量', '超过埃及'],
         accent='还曾反过来征服埃及，当了一百年法老。',
         note='"黑法老"第二十五王朝。自己的麦罗埃文字至今只破译了一半。',
         src='45-被遗漏的世界/01-非洲之角-库施与阿克苏姆.md',
         quote='金字塔数量超过埃及',
         map_year=-700, map_names=['Kush']),

    # ---------------------------------------------------------- 贰 轴心与帝国
    dict(key='athens', ch=1, tag='希腊 · 雅典', year='前 508 — 前 322',
         title=['公民政治的发明者', '也是排除机器的发明者'],
         accent='公民约占人口 10–15%。',
         note='妇女、奴隶、外邦人合计约 85% 被排除在"公民"之外 —— 自由建在三重底座上。',
         src='39-世界文明纪年/02-希腊罗马与拜占庭.md',
         quote='雅典是"公民政治"的发明者,也是"公民"这个概念的排除机器的发明者',
         map_year=-500, map_names=['Greek city-states']),

    dict(key='twelve_tables', ch=1, tag='罗马 · 共和国', year='前 451',
         title=['法律第一次', '被公开挂出来'],
         accent='平民争的不是条文，是"看得见"。',
         note='在此之前法律由祭司垄断解释。写出来，才能被援引、被争论、被改。',
         src='39-世界文明纪年/02-希腊罗马与拜占庭.md',
         quote='罗马成文法起点;平民争取到的"公开"',
         map_year=-400, map_names=['Roman Republic']),

    dict(key='persia', ch=1, tag='波斯 · 阿契美尼德', year='前 550 — 前 330',
         title=['第一个横跨', '亚非欧的帝国'],
         accent='行省、御道、单一金币、宗教宽容。',
         note='定额税取代"来时抢"，是帝国成熟的标志；但它容忍地方精英，动员能力就弱。',
         src='39-世界文明纪年/03-波斯与中亚.md',
         quote='第一个横跨亚非欧的帝国',
         map_year=-500, map_names=['Achaemenid Empire']),

    dict(key='carrhae', ch=1, tag='帕提亚 · 卡莱', year='前 53',
         title=['骑射歼灭', '罗马军团'],
         accent='克拉苏死在这场。',
         note='重步兵在开阔地对骑射，输的不是勇气，是机动与补给。这个教训罗马记了两百年。',
         src='39-世界文明纪年/03-波斯与中亚.md',
         quote='卡莱战役**:帕提亚骑射歼灭罗马军团(克拉苏死)',
         map_year=-100, map_names=['Parthia']),

    dict(key='maurya', ch=1, tag='印度 · 孔雀', year='前 321 — 前 185',
         title=['第一次统一', '不靠天命靠手册'],
         accent='而它的继承者，选了"道德"。',
         note='旃陀罗笈多用《政事论》治国，阿育王用石柱敕令治国 —— 同一王朝的两套技术。',
         src='41-印度诸王朝/02-十六国与孔雀.md',
         quote='印度第一次统一,不是靠"天命",而是靠"武力 + 一本管理手册"',
         map_year=-300, map_names=['Mauryan Empire']),

    dict(key='qin', ch=1, tag='中国 · 秦', year='前 221',
         title=['郡县加编户齐民', '打碎地方精英'],
         accent='波斯容忍地方，秦拆掉地方。',
         note='不是优劣，是"统治深度"与"统治成本"的换算：能极限动员，也就二世而亡。',
         src='39-世界文明纪年/03-波斯与中亚.md',
         quote='波斯"定额税 + 地方自治";秦"郡县 + 编户齐民"',
         map_year=-300, map_names=['Qin']),

    dict(key='trajan', ch=1, tag='罗马 · 帝国', year='117',
         title=['版图最大的一年', '从苏格兰到两河'],
         accent='然后就开始还债。',
         note='图拉真之后，罗马再没有长期扩张。守边成本超过战利品，帝国转入防守。',
         src='39-世界文明纪年/02-希腊罗马与拜占庭.md',
         quote='从苏格兰到美索不达米亚',
         map_year=100, map_names=['Roman Empire']),

    dict(key='caracalla', ch=1, tag='罗马 · 帝国', year='212',
         title=['把公民权', '发给所有人'],
         accent='"公民"从此不值钱，税基却扩大了。',
         note='卡拉卡拉敕令：全体自由民授公民权。权利扩散的另一面，是身份溢价消失。',
         src='39-世界文明纪年/02-希腊罗马与拜占庭.md',
         quote='全体自由民授公民权',
         map_year=200, map_names=['Roman Empire']),

    dict(key='kushan_buddha', ch=1, tag='贵霜 · 犍陀罗', year='前 185 — 320',
         title=['佛像的脸', '是希腊人给的'],
         accent='阿波罗式的面容，塑的是佛陀。',
         note='这 500 年印度政治上最碎、文化上最混血 —— 佛像就是混血的产物，后经西域入华。',
         src='41-印度诸王朝/03-入侵者与贵霜.md',
         quote='佛像的脸,是希腊人给的',
         map_year=100, map_names=['Kushan Empire']),

    # ---------------------------------------------------------- 叁 宗教帝国
    dict(key='gupta', ch=2, tag='印度 · 笈多', year='320 — 550',
         title=['零、十进制', '和那烂陀'],
         accent='梵语、印度教、零 —— 文明在这一段定型。',
         note='政治上是北印为主的分裂期，文化上却是整个"印度文明"的模板期。',
         src='41-印度诸王朝/04-笈多.md',
         quote='零与十进制成熟',
         map_year=400, map_names=['Gupta Empire']),

    dict(key='sassanid', ch=2, tag='波斯 · 萨珊', year='224 — 651',
         title=['国教、官僚', '和一套波斯传统'],
         accent='被阿拉伯灭，但官僚制被阿拉伯接手。',
         note='"波斯化伊斯兰"从这里开始：突厥武力 + 波斯官僚 + 伊斯兰宗教，用了五百年。',
         src='39-世界文明纪年/03-波斯与中亚.md',
         quote='琐罗亚斯德教为国教',
         map_year=500, map_names=['Sasanian Empire']),

    dict(key='byzantium', ch=2, tag='拜占庭 · 东罗马', year='395 — 1453',
         title=['罗马法加基督教', '焊了一千年'],
         accent='它的死，把希腊典籍送去了意大利。',
         note='法典比版图长寿：查士丁尼的《法典》今天仍是大陆法系的底稿。',
         src='42-欧洲诸王朝/01-拜占庭.md',
         quote='焊在一起,撑了一千年',
         map_year=500, map_names=['Eastern Roman Empire']),

    dict(key='aksum', ch=2, tag='非洲 · 阿克苏姆', year='约 100 — 900',
         title=['第一个以基督教', '为国教的国家'],
         accent='比罗马帝国还早。',
         note='自己的吉兹文字至今仍在用；红海贸易让它成了罗马与印度之间的中间商。',
         src='45-被遗漏的世界/01-非洲之角-库施与阿克苏姆.md',
         quote='第一个以基督教为国教的国家',
         map_year=500, map_names=['Axum']),

    dict(key='hijra', ch=2, tag='阿拉伯 · 希吉拉', year='622',
         title=['同一年', '建教与建国'],
         accent='所以"谁来继承"成了永久问题。',
         note='麦地那宪章把迁士、辅士与犹太部落写进同一份盟约 —— 那是"乌玛"的原型。',
         src='39-世界文明纪年/05-伊斯兰世界.md',
         quote='**希吉拉**(迁麦地那)',
         map_year=600, map_names=['Hejaz']),

    dict(key='umayyad', ch=2, tag='阿拉伯 · 倭马亚', year='661 — 750',
         title=['版图最大', '也最不平等'],
         accent='于是被非阿拉伯人推翻。',
         note='把"阿拉伯人优先"制度化到极致，结果是被改宗的波斯人、埃及人联手推翻。',
         src='40-伊斯兰诸王朝/02-倭马亚.md',
         quote='把"阿拉伯人的帝国"做到了极致,也把"非阿拉伯人不平等"制度化到了极致',
         map_year=700, map_names=['Umayyad Caliphate']),

    dict(key='wisdom_house', ch=2, tag='阿拔斯 · 巴格达', year='762 — 861',
         title=['一百年', '成为世界知识中心'],
         accent='希腊、波斯、印度的书，都翻成阿拉伯文。',
         note='翻译运动是"接盘"：它接的不是土地，是亚历山大里亚与君士坦丁堡的书。',
         src='39-世界文明纪年/05-伊斯兰世界.md',
         quote='希腊—波斯—印度知识汇入阿拉伯文',
         map_year=800, map_names=['Abbasid Caliphate']),

    dict(key='talas', ch=2, tag='中亚 · 怛罗斯', year='751',
         title=['一场败仗', '把造纸术送了出去'],
         accent='技术扩散常常走战俘这条路。',
         note='唐与阿拔斯在中亚交手。纸从撒马尔罕一路向西，四百年后进了欧洲。',
         src='39-世界文明纪年/05-伊斯兰世界.md',
         quote='造纸术西传',
         map_year=800, map_names=['Tang Empire', 'Abbasid Caliphate']),

    dict(key='taika', ch=2, tag='日本 · 大化改新', year='645',
         title=['整套唐制搬过来', '一百年后被吃掉'],
         accent='因为它缺唐有的一样东西：官僚的再生机制。',
         note='公地公民、班田收授、租庸调都抄了；科举没抄。没有科举，就没有非世袭的官僚来源。',
         src='44-日本幕府/01-大和与律令制.md',
         quote='日本把唐的"公地公民 + 班田 + 租庸调"整套搬过来,100 年后就被"私有庄园"吃掉了',
         map_year=700, map_names=['Yamato']),

    dict(key='angkor', ch=2, tag='高棉 · 吴哥', year='1113 — 1150',
         title=['世界最大的', '前工业城市'],
         accent='城区约 1,000 平方公里 —— 靠 LiDAR 才看清。',
         note='热带雨林把城市吃掉了，只剩石庙。所以"城市规模"要靠遥感重算，不能靠游记。',
         src='39-世界文明纪年/09-东南亚海洋与非洲美洲.md',
         quote='世界最大前工业城市',
         map_year=1200, map_names=['Khmer Empire']),

    # ---------------------------------------------------------- 肆 三洲并立
    dict(key='jiaozi', ch=3, tag='中国 · 宋', year='1023',
         title=['世界上第一种', '纸币'],
         accent='也是第一次纸币通胀。',
         note='交子起于四川民间，因铁钱太重。政府接手后超发，通胀也就跟着来了。',
         src='49-贸易与钱流/README.md',
         quote='交子(1023/24)**,世界最早纸币',
         map_year=1000, map_names=['Song Empire']),

    dict(key='hre', ch=3, tag='欧洲 · 神圣罗马帝国', year='962 — 1806',
         title=['不是国家', '是一个法律秩序'],
         accent='一个选出来的皇帝、一堆自治的邦、一套帝国法院。',
         note='它的"弱"是设计出来的：用法院代替官僚，用选举办代替继承。',
         src='42-欧洲诸王朝/03-神圣罗马帝国.md',
         quote='它不是"一个国家",是"一个法律秩序"',
         map_year=1000, map_names=['Holy Roman Empire']),

    dict(key='schism', ch=3, tag='基督教 · 东西分裂', year='1054',
         title=['一个信仰', '分成两套教权'],
         accent='此后欧洲的"统一"只在法律与信仰层，不在政治层。',
         note='1054 年互相开除教籍。1204 年第四次十字军攻陷君士坦丁堡，伤口再没愈合。',
         src='39-世界文明纪年/02-希腊罗马与拜占庭.md',
         quote='东西教会大分裂',
         map_year=1000, map_names=['Byzantine Empire', 'Holy Roman Empire']),

    dict(key='magna_carta', ch=3, tag='英格兰 · 大宪章', year='1215',
         title=['王权也要', '受法律约束'],
         accent='但这是贵族的特权，不是普选。',
         note='它约束的是国王对贵族的征收，不是"人人平等"。后世把它读成起点，是重读。',
         src='39-世界文明纪年/06-欧洲中世纪到近代.md',
         quote='"王权也要受法律约束"的具体条文(**贵族特权,不是普选**)',
         map_year=1200, map_names=['Angevin Empire']),

    dict(key='chola', ch=3, tag='印度 · 朱罗', year='9 — 13 世纪',
         title=['南印把海军', '开到苏门答腊'],
         accent='北印在"分"，南印在"通"。',
         note='"通"的那一半，把印度教与佛教送去了东南亚 —— 宗教跟着商船走，不跟着军队走。',
         src='41-印度诸王朝/05-戒日王与南印.md',
         quote='南印把海军开到苏门答腊',
         map_year=1000, map_names=['Chola Empire']),

    dict(key='zimbabwe', ch=3, tag='南部非洲 · 大津巴布韦', year='约 1100 — 1450',
         title=['没有灰浆的', '石城'],
         accent='被殖民者否认"非洲人建造"近一百年。',
         note='用黄金与象牙换中国瓷、印度布 —— 印度洋贸易圈的非洲端。考古把"否认"推翻了。',
         src='45-被遗漏的世界/README.md',
         quote='没有灰浆的石城',
         map_year=1200, map_names=['Great Zimbabwe']),

    dict(key='mali', ch=3, tag='西非 · 马里', year='1312 — 1337',
         title=['沿途撒金', '开罗金价十年不振'],
         accent='一个国王的朝觐，改变了一个远方城市的物价。',
         note='曼萨·穆萨去麦加，随行带金。廷巴克图由此成为学术中心 —— 需求带动了城市。',
         src='45-被遗漏的世界/02-西非三帝国.md',
         quote='**曼萨·穆萨朝觐**,沿途撒金,开罗金价十年不振',
         map_year=1400, map_names=['Mali']),

    # ---------------------------------------------------------- 伍 打碎与重组
    dict(key='mongol', ch=4, tag='草原 · 蒙古', year='1206',
         title=['第一个', '欧亚自由贸易区'],
         accent='打碎旧帝国，重连商路，搬技术。',
         note='草原不是边缘，是主动变量。它做的三件事里，"重连商路"最被低估。',
         src='39-世界文明纪年/07-草原帝国.md',
         quote='建立了第一个"欧亚自由贸易区"',
         map_year=1200, map_names=['Mongol Empire']),

    dict(key='baghdad', ch=4, tag='伊利汗国 · 巴格达', year='1258',
         title=['五百年王朝', '被一次围城终结'],
         accent='同一双手屠城，也建图书馆。',
         note='13–15 世纪的伊朗—中亚，是被"屠城"和"建图书馆"同时塑造的。',
         src='39-世界文明纪年/07-草原帝国.md',
         quote='旭烈兀灭巴格达',
         map_year=1279, map_names=['Ilkhanate']),

    dict(key='ain_jalut', ch=4, tag='马穆鲁克 · 艾因贾鲁特', year='1260',
         title=['蒙古西进的', '唯一一次实质败仗'],
         accent='一场战役，定了三个世纪的边界。',
         note='马穆鲁克赢了，但"军队即政权"的制度无法自我延续，267 年后被火枪国家淘汰。',
         src='39-世界文明纪年/05-伊斯兰世界.md',
         quote='蒙古西进的唯一一次实质败仗',
         map_year=1279, map_names=['Mamluke Sultanate', 'Ilkhanate']),

    dict(key='plague', ch=4, tag='欧洲 · 黑死病', year='1347 — 1351',
         title=['死了三分之一到一半', '劳动力忽然变贵'],
         accent='同一个瘟疫，四种制度反应，四种结局。',
         note='西欧：工资上涨、农奴制瓦解。东欧：农奴制反而加固。差别不在病，在谁有议价权。',
         src='39-世界文明纪年/06-欧洲中世纪到近代.md',
         quote='欧洲死约 **1/3–1/2**',
         map_year=1400, map_names=['France', 'English territory', 'Holy Roman Empire']),

    dict(key='maya_collapse', ch=4, tag='中美洲 · 玛雅', year='800 — 950',
         title=['几十个城市', '同时崩溃'],
         accent='有完整文字、独立的零、精确到日的历法。',
         note='政治体死了，文字没死：玛雅语今天还有约 600 万人在说。生死要分开算。',
         src='45-被遗漏的世界/06-玛雅.md',
         quote='几十个城市同时崩溃',
         map_year=1000, map_names=['Maya city-states']),

    # ---------------------------------------------------------- 陆 白银与火器
    dict(key='ottoman', ch=5, tag='奥斯曼 · 三洲帝国', year='1299 — 1922',
         title=['活了 623 年', '统治三洲多民族'],
         accent='三根支柱：德夫希尔梅、蒂玛尔、米勒特。',
         note='唯一同时做到"活过六百年"和"统治三洲多民族"的伊斯兰帝国。',
         src='40-伊斯兰诸王朝/10-奥斯曼.md',
         quote='623 年,一个"官僚型伊斯兰帝国"',
         map_year=1500, map_names=['Ottoman Empire']),

    dict(key='aztec', ch=5, tag='中美洲 · 阿兹特克', year='1325 — 1521',
         title=['不派官、不驻军', '只要贡品'],
         accent='它是贡赋帝国，不是领土帝国。',
         note='特诺奇蒂特兰约 20 万人。统治靠震慑与贡单，不靠行政 —— 所以一被斩首就塌。',
         src='45-被遗漏的世界/07-阿兹特克.md',
         quote='它不是"领土帝国",是"贡赋帝国"',
         map_year=1500, map_names=['Aztec Empire']),

    dict(key='inca', ch=5, tag='安第斯 · 印加', year='1438 — 1533',
         title=['没有文字、没有车轮', '管了一千万人'],
         accent='道路、仓储、劳役、结绳，代替文字、货币、市场。',
         note='唯一一个"没有市场的大帝国"。管理靠实物账与劳役轮值，不靠价格。',
         src='45-被遗漏的世界/08-印加.md',
         quote='唯一一个"没有市场的大帝国"',
         map_year=1500, map_names=['Inca Empire']),

    dict(key='potosi', ch=5, tag='西属美洲 · 波托西', year='1545 — 1800',
         title=['一座银矿', '产出全球一半以上的银'],
         accent='约 4 万吨。其中三分之一到一半，最终流进了中国。',
         note='张居正的一条鞭法（1581）与波托西银矿（1545）之间，有一条真实的因果链。',
         src='39-世界文明纪年/10-全球一体化1500-1900.md',
         quote='产银约 **4 万吨**(占全球一半以上)',
         map_year=1600, map_names=['Viceroyalty of Peru']),

    dict(key='single_whip', ch=5, tag='中国 · 明', year='1581',
         title=['一条鞭法', '把中国接进了世界银网'],
         accent='此后明亡的原因里，多了"白银断流"这一条。',
         note='白银为什么断，要看日本锁国、美洲减产、欧洲三十年战争 —— 三个外部变量。',
         src='39-世界文明纪年/10-全球一体化1500-1900.md',
         quote='张居正的一条鞭法(1581)与波托西银矿(1545)之间,有一条真实的因果链',
         map_year=1500, map_names=['Ming Chinese Empire']),

    dict(key='akbar', ch=5, tag='印度 · 莫卧儿', year='1526 — 1605',
         title=['用宽容换合作', '用曼萨布达尔换忠诚'],
         accent='活了 150 年，也在阿克巴死后 100 年崩掉。',
         note='少数统治多数的标准答案。同一道题，萨法维选了强制改宗，答案相反。',
         src='41-印度诸王朝/08-莫卧儿-建国到阿克巴.md',
         quote='阿克巴用"宽容"换"合作",用"曼萨布达尔"换"忠诚"',
         map_year=1600, map_names=['Mughal Empire']),

    dict(key='safavid', ch=5, tag='波斯 · 萨法维', year='1501 — 1736',
         title=['把什叶派', '定成国教'],
         accent='今天伊朗的宗教版图，由这里定型。',
         note='一次自上而下的改宗，四百年后还看得见边界 —— 宗教政策是长周期变量。',
         src='39-世界文明纪年/03-波斯与中亚.md',
         quote='**什叶派定为国教** → 今天伊朗的宗教版图由此定型',
         map_year=1600, map_names=['Safavid Empire']),

    dict(key='malacca', ch=5, tag='东南亚 · 马六甲', year='1511',
         title=['贸易国家', '靠收过路费活着'],
         accent='商人地位高，因为合法性来自"让商人赚钱"。',
         note='葡萄牙用炮舰索取通行证（cartaz），把自由贸易变成付费通行 —— 海洋霸权第一次成型。',
         src='39-世界文明纪年/09-东南亚海洋与非洲美洲.md',
         quote='用炮舰强行索取"通行证"(cartaz)',
         map_year=1500, map_names=['Malacca', 'Portugal']),

    # ---------------------------------------------------------- 柒 财政与工业
    dict(key='taj_mahal', ch=6, tag='印度 · 莫卧儿后期', year='1605 — 1707',
         title=['建筑最辉煌', '财政最紧张'],
         accent='泰姬陵与德干战争，在同一个国库里。',
         note='这 102 年最辉煌、最紧张、裂痕最深 —— 三件事是同一件事：把钱花在"看得见"的地方。',
         src='41-印度诸王朝/09-莫卧儿-沙贾汗到奥朗则布.md',
         quote='这 102 年是"建筑最辉煌、财政最紧张、裂痕最深"的一百年',
         map_year=1650, map_names=['Mughal Empire']),

    dict(key='tokugawa', ch=6, tag='日本 · 德川', year='1603 — 1867',
         title=['参勤交代加锁国', '造出 260 年和平'],
         accent='代价是：外部压力一来，它改不动。',
         note='参勤交代是财政武器：把大名的钱耗在路上，就没钱造反。和平是用钱买的。',
         src='44-日本幕府/06-德川幕府.md',
         quote='它用"参勤交代 + 身份制 + 锁国"造出 260 年和平',
         map_year=1650, map_names=['Tokugawa shogunate']),

    dict(key='england_debt', ch=6, tag='英格兰 · 国债', year='1694',
         title=['陪审团、议会、国债', '三样东西一个目的'],
         accent='让有钱人愿意借钱给国家。',
         note='这是欧洲唯一能"跨期融资"的制度。打仗打的是信用，不是银库。',
         src='42-欧洲诸王朝/04-英格兰.md',
         quote='它发明了三样东西:陪审团、议会、国债',
         map_year=1700, map_names=['England and Ireland']),

    dict(key='spain_silver', ch=6, tag='西班牙 · 白银', year='718 — 1898',
         title=['拿到最多的白银', '用来买别国的东西'],
         accent='"资源诅咒"最早的完整样本。',
         note='白银没有变成工业，变成了进口。钱流进来，产业流出去 —— 这是结构，不是运气。',
         src='42-欧洲诸王朝/06-西班牙与葡萄牙.md',
         quote='它拿到了全世界最多的白银,却把它用来买别国的东西',
         map_year=1600, map_names=['Spain']),

    dict(key='city_states', ch=6, tag='意大利 · 城邦', year='1000 — 1800',
         title=['复式记账、汇票、保险', '全都没有国王参与'],
         accent='最基础的几样制度，是商人在无王状态下造的。',
         note='股份公司、公债、常设外交使团也在这里。制度可以是横向长出来的，不必自上而下。',
         src='42-欧洲诸王朝/07-意大利城邦.md',
         quote='复式记账、汇票、股份公司、保险、公债、常设外交使团',
         map_year=1500, map_names=['Venice']),

    dict(key='poland', ch=6, tag='波兰-立陶宛 · 贵族共和', year='1385 — 1795',
         title=['每个贵族', '都有权否决一切'],
         accent='于是它无法征税、无法建军、无法自卫。',
         note='"制度自杀"的完整样本：把 veto 当成自由，结果是被三个邻居分掉。',
         src='42-欧洲诸王朝/09-波兰-立陶宛.md',
         quote='每个贵族都有权否决一切',
         map_year=1600, map_names=['Poland-Lithuania']),

    dict(key='hansa', ch=6, tag='波罗的海 · 汉萨同盟', year='1200 — 1800',
         title=['用禁运而不是战争', '强迫别人让步'],
         accent='商人为了对抗国王与海盗而结成的联盟。',
         note='它没有常备军，控制波罗的海三百年。经济手段能替代的武力，比想象的少。',
         src='42-欧洲诸王朝/08-汉萨同盟与北欧.md',
         quote='用"封锁"(禁运)而不是"战争"来强迫别人让步',
         map_year=1400, map_names=['Kalmar Union', 'Holy Roman Empire']),

    dict(key='vienna1683', ch=6, tag='奥斯曼 · 维也纳', year='1683',
         title=['由攻转守', '的转折点'],
         accent='此后两百年，它一直在退。',
         note='解围失败之后，奥斯曼的军事—财政平衡再没恢复。转折往往不在最惨的那一仗。',
         src='39-世界文明纪年/05-伊斯兰世界.md',
         quote='奥斯曼由攻转守的转折点',
         map_year=1700, map_names=['Ottoman Empire', 'Holy Roman Empire']),

    # ---------------------------------------------------------- 捌 大分流
    dict(key='deindustrial', ch=7, tag='印度 · 英属', year='1757 — 1947',
         title=['不是落后才被殖民', '是殖民造成了去工业化'],
         accent='18 世纪孟加拉织工买得起铜器；1830 年代骨瘦如柴。',
         note='同一种"自由贸易"，在不同位置上后果相反 —— 因为它发生在实力不对等的两方之间。',
         src='39-世界文明纪年/04-印度次大陆.md',
         quote='不是"印度落后所以被殖民",而是"被殖民的过程本身造成了去工业化"',
         map_year=1900, map_names=['British Raj']),

    dict(key='france', ch=7, tag='法国 · 大革命', year='1789',
         title=['绝对君主做到极致', '革命也做得最彻底'],
         accent='它给全欧洲输出了"主权在民"。',
         note='一个把中央集权推到顶的国家，反而造出了最激进的平等话语 —— 集权和革命同源。',
         src='42-欧洲诸王朝/05-法兰西.md',
         quote='法国用一场革命,给全欧洲输出了"主权在民"',
         map_year=1800, map_names=['France']),

    dict(key='industry', ch=7, tag='英国 · 工业革命', year='1750 — 1850',
         title=['为什么是这里', '先跑起来'],
         accent='答案不在文化优越，在四件事同时凑齐。',
         note='政治碎片化造成的竞争、教会与王权的二元、黑死病后劳动变贵、煤与海。',
         src='39-世界文明纪年/06-欧洲中世纪到近代.md',
         quote='为什么在 1750 年后突然跑赢全世界',
         map_year=1800, map_names=['United Kingdom']),

    dict(key='berlin', ch=7, tag='非洲 · 柏林会议', year='1884',
         title=['用尺子', '划分一块大陆'],
         accent='没有一个非洲人在场。',
         note='国界被画成直线，把族群切成两半、把对手塞进一国 —— 这些线今天还在。',
         src='39-世界文明纪年/10-全球一体化1500-1900.md',
         quote='非洲被"用尺子"划分',
         map_year=1900, map_names=['Congo', 'Cape Colony', 'Algeria', 'Angola']),

    dict(key='meiji', ch=7, tag='日本 · 明治维新', year='1868',
         title=['不是革命', '是一场借名的政变'],
         accent='用"王政复古"夺权，再用"废藩置县"集权。',
         note='口号指向过去，动作指向未来 —— 这是改革能过政治关的常见结构。',
         src='44-日本幕府/07-幕末与明治维新.md',
         quote='明治维新不是"革命",是一场"以天皇名义进行的政变"',
         map_year=1900, map_names=['Imperial Japan']),

    dict(key='ww1', ch=7, tag='欧洲 · 一战', year='1914',
         title=['一体化造出的能力', '用来互相摧毁'],
         accent='"全球化"从 1492 开始，每一轮都伴随暴力。',
         note='铁路、电报、国债、征兵、普查 —— 同一套国家能力，既能连成网，也能组织总动员。',
         src='39-世界文明纪年/10-全球一体化1500-1900.md',
         quote='一体化产生的能力,用来互相摧毁',
         map_year=1900, map_names=['Germany', 'France',
                                    'United Kingdom of Great Britain and Ireland',
                                    'Russian Empire', 'Austria Hungary']),
]


def plain(s):
    """去掉 ** 与 `，用于排版。引文断言用的是原文，不是这个。"""
    return s.replace('**', '').replace('`', '')


def by_chapter(ch):
    return [c for c in CARDS if c['ch'] == ch]


def stats():
    import collections
    n = collections.Counter(c['ch'] for c in CARDS)
    return [n[i] for i in range(len(CHAPTERS))]
