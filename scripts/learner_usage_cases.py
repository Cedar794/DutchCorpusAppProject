"""Small, intentionally explicit regression set for the Dutch learning dictionary.

Keep the public URLs working and check the distinction between the examples.
Test both result data and the released entry instead of testing the import alone.
The terms below are required teaching concepts, not replacement dictionary data.
"""

# Public ID, display spelling, reviewed parts of speech, required concepts.
CASES = """877 David PROPN 大卫
427 voordat CONJ 之前
5472 weerstand NOUN 反对 阻力 电阻
261 week ADJ,NOUN 一周 软
7594 capaciteit NOUN 容量 能力
4559 koor NOUN 合唱 齐声
7477 relevant ADJ 相关
925 snijden VERB 切 相交
294 precies ADJ,ADV,INTJ 正好 确切 没错
7841 chronisch ADJ 慢性
2396 gebeurtenis NOUN 事件
2226 behoren AUX,VERB 属于 应当
11307 vakman NOUN 行家 工匠
853 scheiden VERB 离婚 隔开
2255 plat ADJ,ADV,NOUN,PART 瘪 瘫痪
10950 beslag NOUN 面糊 查封 占用
7704 minimum ADV,NOUN 最低
9127 ongewenst ADJ 不受欢迎
1697 schenken VERB 赠 斟 关注
2146 roos ADJ,NOUN,PROPN 玫瑰 头皮屑 靶心
1482 bruiloft NOUN 婚礼
1640 steunen VERB 支持 倚靠
4764 christelijk ADJ 基督教
1811 illegaal ADJ,ADV,NOUN 非法
5099 opzicht NOUN 方面 相对
857 beslissen VERB 决定 裁决
351 water NOUN 水 水域
545 deel NOUN,VERB 部分 份额 共用
3305 bereiden VERB 烹调 配制
3500 data NOUN 数据 日期
1307 beroemd ADJ 著名
7985 blog NOUN 博客 博文
7626 werkplaats NOUN 车间 工作
11484 flexibel ADJ 变通 柔韧
365 vier NOUN,NUM 四 四分
9323 benadrukken VERB 强调 重读
625 men PRON 人们
3396 kabel NOUN 电缆 缆绳
3182 commissie NOUN 委员会 佣金
3682 verwelkomen VERB 迎接 欢迎
5037 database NOUN 数据库
1983 natuur NOUN 自然 天性
1146 m NOUN,SYM 米 字母
492 waarschijnlijk ADJ,ADV 很可能
431 mogelijk ADJ,ADV 尽可能 潜在
5499 ondersteunen VERB 支撑 支持 佐证
3026 passie NOUN 热情 受难
7412 onderhoud NOUN 保养 会谈
2164 dekking NOUN 保险 掩护
953 feit NOUN 事实 行为
512 kosten NOUN,VERB 费用 耗费
219 idee NOUN 想法
3280 versie NOUN 版本 说法
546 elk DET,PRON 每个
9891 concreet ADJ 具体
916 controle NOUN 检查 监督 掌控
4065 reeds ADV 已经
68 bij ADP,ADJ,NOUN 旁边 蜜蜂 清醒
983 rechts ADJ,ADV,NOUN 右侧的 右翼 惯用右手
1043 koningin NOUN 女王 王后 寡居 蜂王
3153 oorzaak NOUN 原因
691 zak NOUN 袋子 口袋 袋状器官
3016 college NOUN 课程 学院
7660 wijziging NOUN 修改
7692 potentieel ADJ,ADV,NOUN 潜力 潜在
4797 Jan ABBR,NOUN,PROPN 男子名 一月
1157 Paul PROPN 保罗
3490 noodzakelijk ADJ 必要
2495 junior ADJ,NOUN,PROPN 初级
302 moment NOUN 时刻 力矩
2287 Christus ADV,NOUN,PROPN 基督
88 krijgen AUX,VERB 得到 患上
4858 ijzer NOUN,PROPN 铁 伊瑟尔河
1389 talent NOUN 天赋
6469 zelfstandig ADJ,ADV 独立
407 zes NOUN,NUM 六 六分
424 sinds ADP,CONJ 以来
7738 dateren VERB 追溯 注明日期
1813 Europa PROPN 欧洲
6184 a. ABBR 全称不详
640 bewegen VERB 移动 劝动
2764 bevatten VERB 包括 理解
541 erin PRON-ADV 里面
2358 daarover PRON-ADV 关于 从那
798 raad NOUN 建议 委员会
8695 categorie NOUN 类别
5216 rente NOUN 利息 利率
679 knap ADJ,ADV,INTJ,NOUN 好看 聪明""".splitlines()

# Query spelling, canonical lookup headword, a term in the selected sense.
INFLECTIONS = (
    ('Roos', 'roos', '女子名'), ('IJzer', 'ijzer', '河'),
    ('M', 'm', '大写字母'), ('belg', 'Belg', '挽马'), ('belgen', 'Belg', '挽马'),
    ('Belgen', 'Belg', '比利时人'), ('Schotten', 'schot', '苏格兰人'),
    ('schotten', 'schot', '隔板'), ('schiep', 'scheppen', '创造'),
    ('schepte', 'scheppen', '舀'), ('overhaald', 'overhalen', '说服'),
    ('zeefde', 'zeven', '过筛'), ('elfen', 'elf', '精灵'),
    ('overgelegd', 'overleggen', '提交'), ('legde over', 'overleggen', '出示'),
    ('vrij.', 'vrij', '星期五'), ('Vrij.', 'vrij', '星期五'),
    ('vr.', 'vrijdag', '星期五'), ('Vr.', 'vrijdag', '星期五'), ('vr', 'vrijdag', '星期五'),
    ('feb.', 'februari', '二月'), ('Sept.', 'september', '九月'),
    ('bijtte', 'bijten', '冰'), ('Joh.', 'joh', '约翰'), ('richard', 'Richard', '富人'),
    ('overgeladen', 'overladen', '转装'), ('laadden over', 'overladen', '转运'),
    ('weggen', 'weg', '面包'), ('Sluise', 'sluis', '斯勒伊斯'),
    ('kennisje', 'kennis', '熟人'), ('wijsjes', 'wijs', '旋律'),
    ('verzetje', 'verzet', '消遣'), ('briljantje', 'briljant', '钻石'),
    ('rechtser', 'rechts', '右翼'), ('rechtsere', 'rechts', '右翼'),
    ('linkser', 'links', '左翼'), ('linksere', 'links', '左翼'),
    ('grager', 'graag', '热切'), ('gragere', 'graag', '热切'),
    ('gatjes', 'gat', '屁股'), ('ietsjes', 'iets', '稍微'),
    ('Franken', 'frank', '法兰克人'), ('Slaven', 'slaaf', '斯拉夫人'),
    ('Chinesen', 'Chinese', '中国女子'), ('Perzen', 'pers', '波斯人'),
    ('redens', 'reden', '比率'), ('posts', 'post', '帖子'),
    ('boots', 'boot', '靴'), ('dallen', 'dal', '砖'), ('flaps', 'flap', '襟翼'),
    ('a.s.', 'aanstaande', '即将'), ('aanstaand', 'aanstaande', '即将'),
)
MULTI = {
    'vier': 'vieren', 'vieren': 'vier', 'data': 'datum', 'deel': 'delen',
    'onderhoud': 'onderhouden', 'blog': 'bloggen', 'bereid': 'bereiden',
    'zeef': 'zeven', 'zeven': 'zeef',
}
SAME_SPELLING = {
    'beslissen': 'beslist', 'benadrukken': 'benadrukt', 'bereiden': 'bereid',
    'bevatten': 'bevat', 'bewegen': 'bewogen',
}
COLLOCATIONS = (
    ('het koud hebben', 'hebben', '感到'), ('ik heb het koud', 'hebben', '感到'),
    ('het warm hebben', 'hebben', '感到'), ('het druk hebben', 'hebben', '感到'),
    ('honger hebben', 'hebben', '饿'), ('ik krijg het koud', 'krijgen', '开始'),
    ('pas twee', 'pas', '仅仅'), ('pas net', 'pas', '仅仅'),
    ('ik heb pas twee pagina’s gelezen', 'pas', '仅仅'),
    ('tien over acht', 'over', '报时'), ('tien voor acht', 'voor', '报时'),
    ('kwart over drie', 'over', '报时'), ('kwart voor drie', 'voor', '报时'),
    ('half drie', 'half', '半点'), ('weer thuis', 'weer', '恢复'),
    ('hoe laat', 'hoe', '程度'), ('hoe laat is het', 'hoe', '程度'),
    ('hoe oud ben je', 'hoe', '程度'), ('hoe lang', 'hoe', '程度'),
    ('hoelang duurt het', 'hoelang', '多久'), ('op zoek naar', 'op zoek', '寻找'),
    ('uiterst rechtse', 'rechts', '右侧'),
    ('de linker deur', 'linker', '左侧的'), ('de rechter deur', 'rechter', '右侧的'),
    ('het meest rechtse raam', 'rechts', '右侧的'), ('het meest linkse raam', 'links', '左侧的'),
    ('de meest rechtse knop', 'rechts', '右侧的'), ('de meest linkse knop', 'links', '左侧的'),
    ('een linkse partij', 'links', '左翼'), ('een rechtse partij', 'rechts', '右翼'),
    ('linksaf gaan', 'linksaf', '向左'), ('rechtsaf gaan', 'rechtsaf', '向右'),
    ('sla hier links af', 'links', '向左'), ('sla hier rechts af', 'rechts', '向右'),
    ('links afslaan', 'links', '向左'),
    ('een abonnement nemen', 'abonnement', '订阅'), ('de sleutel tot succes', 'sleutel', '关键'),
    ('voor het ontbijt', 'ontbijt', '早餐'), ('na het ontbijt', 'ontbijt', '早餐'),
    ('voor de lunch', 'lunch', '午餐'), ('na de lunch', 'lunch', '午餐'),
    ('voor het avondeten', 'avondeten', '晚餐'), ('na het avondeten', 'avondeten', '晚餐'),
    ('na een tijdje', 'na', '之后'), ('over een tijdje', 'over', '再过'),
    ('voor de deadline', 'voor', '之前'), ('na de deadline', 'na', '之后'),
    ('na het eten', 'na', '之后'), ('na de afgesproken tijd', 'na', '之后'),
    ('nadat er iets is gebeurd', 'nadat', '之后'), ('geen tijd hebben', 'tijd', '可用的时间'),
    ('boodschappen doen', 'boodschap', '食品杂货'), ('een boodschap doen', 'boodschap', '差事'),
    ('zou u mij kunnen helpen', 'zullen', '委婉'), ('zullen we', 'zullen', '提议'),
    ('je hoeft niet te komen', 'hoeven', '需要'), ('je mag niet komen', 'mogen', '获准'),
    ('dat wil zeggen', 'willen', '意指'), ('bijna gemist', 'missen', '错过'),
    ('voor een schijntje', 'schijntje', '极低'), ('ten zeerste', 'zeer', '非常'),
    ('bijna gratis', 'bijna', '几乎'), ('tegen betaling', 'betaling', '支付'),
    ('nog nooit', 'nooit', '从不'), ('bijna nooit', 'nooit', '从不'),
    ('net op tijd', 'net', '正好'), ('ruim op tijd', 'ruim', '绰绰有余'),
    ('te vroeg', 'vroeg', '提早'), ('geen cent betalen', 'cent', '一分钱'),
    ('om de', 'om', '每隔'), ('om de dag', 'om', '每隔'),
    ('aandacht schenken aan', 'schenken', '关注'), ('in koor', 'koor', '齐声'),
    ("met z'n vieren", 'vieren', '四个人'), ('arm aan', 'arm', '含量低'),
    ('tijd in beslag nemen', 'beslag', '占用'), ('in de week zetten', 'week', '浸泡'),
    ('in dit opzicht', 'opzicht', '方面'), ('geen hout snijden', 'snijden', '说不通'),
    ('plat praten', 'plat', '口音'), ('erin slagen', 'slagen', '成功'),
    ('om de trein te halen', 'om', '为了'), ('om de andere dag', 'om', '每隔'),
    ('dank je wel', 'dankjewel', '谢谢你'), ('dank u wel', 'dankuwel', '谢谢您'),
    ('dank jullie wel', 'dankjulliewel', '谢谢你们'), ('tot ziens', 'ziens', '再见'),
    ('graag gedaan', 'graag', '乐意'), ('op tijd', 'tijd', '时刻'),
    ('goede morgen', 'morgen', '早晨'), ('te laat', 'laat', '很晚'),
    ('voordat er iets gebeurt', 'voordat', '之前'), ('over drie dagen', 'over', '再过'),
    ('binnen drie dagen', 'binnen', '时间内'), ('ergens achter komen', 'erachter komen', '发现'),
    ('in de weer zijn', 'weer', '忙碌'), ('aanstaande vrijdag', 'aanstaande', '即将'),
    ('het vervelende', 'vervelend', '麻烦'), ('op de kleintjes letten', 'kleintje', '小额'),
    ('ik ben het zat', 'zat', '受够'), ('tijd zat', 'zat', '足够'),
    ('wees voorzichtig', 'zijn', '状态'), ('baden in het zweet', 'baden', '浸在'),
    ('geen dank', 'dank', '感谢'), ('dat geeft niet', 'geven', '要紧'),
    ('goed zijn in', 'goed', '擅长'), ('ergens goed in zijn', 'goed', '擅长'),
    ('om de twee weken', 'om', '每隔'), ('hoe gaat het', 'gaan', '如何'),
    ('met iemand afspreken', 'afspreken', '见面'), ('een slaapje doen', 'slaap', '睡眠'),
    ('met een gerust geweten', 'geweten', '良心'), ('voer voor discussie', 'voer', '讨论'),
)


def check(ok, word, problem):
    if not ok:
        raise ValueError(f'Usage case failed for {word!r}: {problem}')


async def check_auxiliary_and_corpus(service):
    for form in ('zou', 'zouden'):
        match = (await service.lookup(form))['best_match']
        check(match and match['lemma'] == 'zullen' and not match.get('reading'),
              form, 'ambiguous auxiliary form')
    entry = await service.entry(match['lemma_id'], sense_limit=50)
    for term in ('假设', '委婉', '据说', '推测', '提议'):
        check(any(term in s['translation_zh'] and s['pos'] == 'AUX'
                  for s in entry['senses']['items']), 'zullen', term)
    translations = []
    for lid, eid in ((1066, 7138), (2468, 7139)):
        entry = await service.entry(lid, example_limit=20)
        example = next((e for e in entry['corpus_examples']['items']
                        if e['lemma_example_id'] == eid), None)
        check(example and 'kennissen' in example['ex_nl'], eid, 'missing corpus example')
        zh = next(t['translation'] for t in example['translations'] if t['lang'] == 'zh')
        check('熟人' in zh and '一位' not in zh, eid, 'kennissen is plural')
        translations.append(zh)
    check(len(set(translations)) == 1, 'kennissen', 'conflicting translations of shared example')


async def check_definition_scope(service):
    # Keep the right to use a service distinct from the pass shown at the door.
    # These stable links also exercise older example IDs after a correction.
    cases = {
        7958: (
            (23424, '订阅', 'publication', 'tijdschrift', 161, '报纸'),
            (23425, '使用权', 'service', 'recht om', 9359, '套餐'),
            (8092, '通票', 'pass', 'als abonnee', 41023, '通票'),
        ),
        552: ((19071, '关键', 'crucial factor', 'begrijpen of te bereiken', 25528, '关键'),),
        295: (
            (26045, '身份证件', 'identity document', 'wie je bent', 13372, '身份证件'),
            (17055, '休假证', 'leave pass', 'verlofpas', 24756, '休假证'),
        ),
        11467: ((4419, '登记记录', 'registration record', 'vermelding', 23512, '登记记录'),),
    }
    for lid, readings in cases.items():
        entry = await service.entry(lid, sense_limit=50, example_limit=20)
        by_id = {s['sense_id']: s for s in entry['senses']['items']}
        for sid, zh, en, nl, eid, translation in readings:
            s = by_id.get(sid)
            check(s and zh in s['translation_zh'] and en in s['translation_en']
                  and nl in s['definition_nl'], sid, 'definition scope')
            check(any(translation in t['translation'] for e in s['examples']['items']
                      if e['example_id'] == eid for t in e['translations'] if t['lang'] == 'zh'),
                  eid, 'example and meaning disagree')
    return sum(map(len, cases.values()))


async def check_directions(service):
    for stem, side, wing, hand in (('links', '左侧的', '左翼', '惯用左手'),
                                  ('rechts', '右侧的', '右翼', '惯用右手')):
        # The same attributive spelling occurs in directions and politics.
        match = (await service.lookup(stem + 'e'))['best_match']
        check(match and match['lemma'] == stem and not match.get('reading'),
              stem, 'ambiguous adjective')
        entry = await service.entry(match['lemma_id'], sense_limit=50)
        adjectives = [row for row in entry['senses']['items'] if row['pos'] == 'ADJ']
        for term in (side, wing, hand):
            check(any(term in row['translation_zh'] for row in adjectives), stem, term)
        spatial = next(row for row in adjectives if side in row['translation_zh'])
        check('比利时' in spatial['usage_note'] and any(
            'meest ' + stem + 'e ' in e['ex_nl'] for e in spatial['examples']['items']),
            stem, 'spatial adjective example or usage')
        hit = (await service.lookup(stem + 'af'))['best_match']
        turn = (await service.entry(hit['lemma_id']))['senses']['items'][0]
        check(stem + ' afslaan' in turn['usage_note'] and any(
            'ga je ' + stem + 'af' in e['ex_nl'] for e in turn['examples']['items']),
            stem, 'split separable verb and direction adverb')
    golf = (await service.entry(821, sense_limit=50))['senses']['items']
    check(any(s['sense_id'] == 14804 and s['article'] == 'de' and any(
              'de links ' in e['ex_nl'] for e in s['examples']['items']) for s in golf),
          'links', 'golf course as a standalone noun')


async def verify_usage(service):
    await check_auxiliary_and_corpus(service)
    await check_directions(service)
    scope_cases = await check_definition_scope(service)
    tested = set()
    for line in CASES:
        key, word, tags, *terms = line.split()
        lid = int(key)
        check(lid not in tested, word, 'duplicate test id')
        tested.add(lid)
        match = (await service.lookup(word.lower()))['best_match']
        check(match and match['lemma_id'] == lid, word, 'legacy search URL')
        entry = await service.entry(lid, sense_limit=50, example_limit=20)
        check(entry and entry['lemma'] == word, word, 'display spelling')
        items = entry['senses']['items']
        check({s['pos'] for s in items} == set(tags.split(',')), word, 'parts of speech')
        for term in terms:
            check(any(term in s['translation_zh'] for s in items), word, term)
        if word == 'a.':
            check(entry['entry_kind'] == 'unresolved', word, 'unknown abbreviation')
        else:
            check(any(s['source_type'] == 'reference' for s in entry['sources']), word, 'references')
        if word in SAME_SPELLING:
            forms = [f for f in entry['forms']['items'] if f['form'] == SAME_SPELLING[word]]
            tense = '过去式复数' if word == 'bewegen' else '现在时'
            check(len(forms) == 1 and all(t in forms[0]['display_label_zh']
                                          for t in (tense, '过去分词')), word, 'combined roles')
        if word in ('men', 'data'):
            check(all(f['form'] == word for f in entry['forms']['items']), word, 'unrelated forms')
        if word in ('vier', 'waarschijnlijk', 'data'):
            check(len(items) == 2, word, 'deduplicated readings')
        if word == 'week':
            check('七' not in items[0]['translation_zh'] and items[0]['article'] == 'de',
                  word, 'primary temporal sense')
        if word == 'beslag':
            check(any(s['article'] == 'het' and '扣押' in s['translation_zh'] for s in items),
                  word, 'legal noun article')
        if word == 'zak':
            organs = [s for s in items if '袋状器官' in s['translation_zh']]
            check(len(organs) == 1 and len(organs[0]['examples']['items']) >= 2,
                  word, 'generic sac with two distinct examples')
        if word == 'schenken':
            texts = [x['ex_nl'].casefold() for s in items for x in s['examples']['items']]
            check(any('aandacht' in t for t in texts), word, 'missing collocation')
        if word == 'deel':
            check({'de', 'het'} <= {s['article'] for s in items}, word, 'different noun articles')
        if word == 'verwelkomen':
            check('迎接' in items[0]['examples']['items'][0]['translations'][0]['translation'],
                  word, 'mismatched welcome example')
    # A month abbreviation has its own canonical month entry as well as
    # a secondary reading on the name. Both paths must lead to the month.
    month = (await service.lookup('jan.'))['best_match']
    check(month and month['lemma'] == 'januari' and month['form'] == 'jan.', 'jan.', 'month expansion')
    january = await service.entry(month['lemma_id'])
    check(january['senses']['items'][0]['translation_zh'] == '一月', 'jan.', 'month meaning')
    name = await service.entry(4797)
    check(any(s['display_lemma'] == 'jan.' and s['pos'] == 'ABBR' and '一月' in s['translation_zh']
              for s in name['senses']['items']), 'Jan', 'month abbreviation on the name')
    # The dictionary also has a standalone Monday abbreviation. Its exact
    # headword takes priority over the same surface form of maandag.
    for query in ('ma.', 'Ma.'):
        match = (await service.lookup(query))['best_match']
        check(match and match['lemma'] == 'ma.', query, 'standalone abbreviation')
        abbreviation = await service.entry(match['lemma_id'])
        senses = abbreviation['senses']['items']
        check(len(senses) == 1 and senses[0]['pos'] == 'ABBR'
              and '星期一' in senses[0]['translation_zh'], query, 'weekday abbreviation')
        target = next((a for a in abbreviation['alternatives'] if a['lemma'] == 'maandag'), None)
        check(target, query, 'weekday link')
        monday = await service.entry(target['lemma_id'])
        check('星期一' in monday['senses']['items'][0]['translation_zh'], query, 'weekday meaning')
    for spelling, expected, term in INFLECTIONS:
        match = (await service.lookup(spelling))['best_match']
        check(match and match['lemma'] == expected and 'reading' in match, spelling, 'case or form')
        entry = await service.entry(match['lemma_id'], sense_limit=50)
        sid = match['reading']['sense_id']
        check(any(s['sense_id'] == sid and term in s['translation_zh']
                  for s in entry['senses']['items']), spelling, 'wrong linked sense')
    for spelling, head in (
        ('overlegd', 'overleggen'), ('spreek af', 'afspreken'), ('spreekt af', 'afspreken'), ('spreken af', 'afspreken'),
        ('werkten over', 'overwerken'), ('kwamen terug', 'terugkomen'), ('legde uit', 'uitleggen'),
        ('spotgoedkope', 'spotgoedkoop'), ('peperdure', 'peperduur'), ('voor niks', 'voor niets'),
        ('pannenkoekje', 'pannenkoek'), ('pannenkoekjes', 'pannenkoek'),
        ('sluisje', 'sluis'), ('sluisjes', 'sluis'), ('slaapje', 'slaap'), ('slaapjes', 'slaap'),
        ("webpagina's", 'webpagina'), ('goeiemiddag', 'goedemiddag'),
    ):
        match = (await service.lookup(spelling))['best_match']
        check(match and match['lemma'] == head and match['form'] == spelling, spelling, 'inflection')
        entry = await service.entry(match['lemma_id'], form_limit=100)
        check(any(f['form'] == spelling for f in entry['forms']['items']), spelling, 'visible form')
    dual = (await service.lookup('voor niets'))['best_match']
    check(dual and dual['lemma'] == 'voor niets', 'voor niets', 'dual reading')
    both = await service.entry(dual['lemma_id'])
    check(any('免费' in s['translation_zh'] for s in both['senses']['items'])
          and any('徒劳' in s['translation_zh'] for s in both['senses']['items']),
          'voor niets', 'missing meaning')
    for prefix in ('pannenkoekj', 'slaapj', 'spreek a'):
        suggestions = (await service.suggest(prefix))['suggestions']
        check(suggestions and any(s['match_type'] == 'form_prefix' for s in suggestions),
              prefix, 'incomplete form should have a prefix match')
        check(not any(s['match_type'].endswith('_exact') and (s['form'] or s['lemma']) != prefix
                      for s in suggestions), prefix, 'incorrect exact match')
    shared = [('aanstaand', 'aanstaande', 'aanstaan'), ('kleintjes', 'kleintje', 'klein'),
              ('vervelende', 'vervelend', 'vervelen')]
    # The unqualified query should not jump straight to the specialised use.
    for lid, spelling, sid in ((1434,'vervelende',5361), (2225,'kleintjes',40813),
                               (4971,'primitieve',37979), (1645,'kastje',28137)):
        hit = (await service.lookup(spelling))['best_match']
        check(hit and (hit.get('reading') or {}).get('sense_id') != sid, spelling, 'forced sense')
        entry = await service.entry(lid)
        check(any(r['sense_id'] == sid and r.get('auto_select') is False
                  for r in entry['readings']), spelling, 'display-only reading')
    separate = {
        'zat': ('受够', {'zitten', 'zaterdag'}), 'geweten': ('良心', {'weten', 'wijten'}),
        'baden': ('洗澡', {'bidden', 'bad'}), 'zagen': ('锯', {'zien', 'zaag'}),
        'voer': ('饲料', {'voeren', 'varen'}), 'wees': ('孤儿', {'zijn', 'wijzen'}),
        'bekende': ('熟人', {'bekend', 'bekennen'}), 'schijntje': ('价钱', {'schijn'}),
        'bewogen': ('动荡', {'bewegen'}), 'bedankt': ('谢谢', {'bedanken'}),
        'linker': ('左侧的', {'link', 'links'}), 'rechter': ('法官', {'recht'}),
        'rechtshandig': ('惯用右手', set()), 'treinstation': ('火车站', set()),
    }
    for spelling, (meaning, others) in separate.items():
        match = (await service.lookup(spelling))['best_match']
        check(match and match['lemma'] == spelling, spelling, 'standalone headword')
        entry = await service.entry(match['lemma_id'])
        check(meaning in entry['senses']['items'][0]['translation_zh'], spelling, 'primary sense')
        check(others <= {a['lemma'] for a in entry['alternatives']}, spelling, 'missing alternatives')
    for spelling, expected, other in shared:
        match = (await service.lookup(spelling))['best_match']
        check(match and match['lemma'] == expected, spelling, 'primary form interpretation')
        entry = await service.entry(match['lemma_id'])
        form = next((f for f in entry['forms']['items'] if f['form'] == spelling), None)
        check(form and other in {a['lemma'] for a in form.get('alternatives', [])},
              spelling, 'shared spelling link')
    for spelling, target in MULTI.items():
        match = (await service.lookup(spelling))['best_match']
        check(match and match['lemma'] == spelling, spelling, 'headword priority')
        entry = await service.entry(match['lemma_id'])
        check(target in {a['lemma'] for a in entry['alternatives']}, spelling, target)
    for phrase, target, meaning in COLLOCATIONS:
        hit = (await service.lookup(phrase))['best_match']
        check(hit and hit['lemma'] == target and hit['match_type'] == 'phrase', phrase, 'collocation')
        check(hit['reading'].get('translation_zh') and hit['reading'].get('translation_en'),
              phrase, 'collocation translation')
        entry = await service.entry(hit['lemma_id'], sense_limit=50)
        check(any(s['sense_id'] == hit['reading']['sense_id'] and meaning in s['translation_zh']
                  for s in entry['senses']['items']), phrase, 'sense of usage')
    suggestions = (await service.suggest('om de', 10))['suggestions']
    written = [item['reading']['spelling'] for item in suggestions]
    check(written[0] == 'om de' and 'om de dag' in written and 'om de tien minuten' in written
          and len(set(written)) == len(written) and all(p.startswith('om de') for p in written),
          'om de', 'suggestions')
    shopping = (await service.suggest('boodschappen d', 10))['suggestions']
    check(any((s.get('reading') or {}).get('spelling') == 'boodschappen doen'
              for s in shopping), 'boodschappen doen', 'missing phrase suggestion')
    return {'usage_cases': len(tested), 'scope_cases': scope_cases,
            'linked_forms': len(INFLECTIONS), 'month_routes': 2, 'weekday_routes': 2,
            'alternative_links': len(MULTI), 'shared_form_cases': len(shared) + len(separate), 'usage_phrases': len(COLLOCATIONS)}
