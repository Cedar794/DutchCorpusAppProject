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
294 precies ADJ,ADV 正好 确切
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
983 rechts ADJ,ADV,NOUN 右边 右翼
1043 koningin NOUN 女王 王后 蜂王
3153 oorzaak NOUN 原因
691 zak NOUN 袋子 口袋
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
    ('schepte', 'scheppen', '舀'), ('overlegd', 'overleggen', '商量'),
    ('zeefde', 'zeven', '过筛'), ('elfen', 'elf', '精灵'),
    ('overgelegd', 'overleggen', '提交'), ('legde over', 'overleggen', '出示'),
)
MULTI = {
    'vier': 'vieren', 'vieren': 'vier', 'data': 'datum', 'deel': 'delen',
    'onderhoud': 'onderhouden', 'blog': 'bloggen', 'bereid': 'bereiden',
    'zeef': 'zeven', 'zeven': 'zeef',
}
SAME_SPELLING = {
    'beslissen': 'beslist', 'benadrukken': 'benadrukt', 'bereiden': 'bereid',
}
COLLOCATIONS = (
    ('om de', 'om', '每隔'), ('om de dag', 'om', '每隔'),
    ('aandacht schenken aan', 'schenken', '关注'), ('in koor', 'koor', '齐声'),
    ("met z'n vieren", 'vieren', '四个人'), ('arm aan', 'arm', '含量低'),
    ('tijd in beslag nemen', 'beslag', '占用'), ('in de week zetten', 'week', '浸泡'),
    ('in dit opzicht', 'opzicht', '方面'), ('geen hout snijden', 'snijden', '说不通'),
    ('plat praten', 'plat', '口音'), ('erin slagen', 'slagen', '成功'),
    ('om de trein te halen', 'om', '为了'), ('om de andere dag', 'om', '每隔'),
)


def check(ok, word, problem):
    if not ok:
        raise ValueError(f'Usage case failed for {word!r}: {problem}')


async def verify_usage(service):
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
            check(len(forms) == 1 and all(t in forms[0]['display_label_zh']
                                          for t in ('现在时', '过去分词')), word, 'combined roles')
        if word in ('men', 'data'):
            check(all(f['form'] == word for f in entry['forms']['items']), word, 'unrelated forms')
        if word in ('vier', 'waarschijnlijk', 'data'):
            check(len(items) == 2, word, 'deduplicated readings')
        if word == 'week':
            check('七' not in items[0]['translation_zh'] and items[0]['article'] == 'de',
                  word, 'primary temporal sense')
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
    for spelling, expected, term in INFLECTIONS:
        match = (await service.lookup(spelling))['best_match']
        check(match and match['lemma'] == expected and 'reading' in match, spelling, 'case or form')
        entry = await service.entry(match['lemma_id'], sense_limit=50)
        sid = match['reading']['sense_id']
        check(any(s['sense_id'] == sid and term in s['translation_zh']
                  for s in entry['senses']['items']), spelling, 'wrong linked sense')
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
    return {'usage_cases': len(tested), 'linked_forms': len(INFLECTIONS), 'month_routes': 2,
            'alternative_links': len(MULTI), 'usage_phrases': len(COLLOCATIONS)}
