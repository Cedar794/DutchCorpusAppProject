# 学习版词库发布与回滚

学习版把校订结果写入独立的 `learner` 架构。原词表、原始译文、语料、来源和原向量仍在原位置。网站的查词、联想、释义、语义检索和例句接口在进程启动时锁定同一版次。将数据库中的版次切换后需要重启服务。

## 内容维护

每个源义项在 `decisions` 中有且只有一个决定。保留原义项时映射到自身，归并时映射到同词头下的代表 ID，撤下时保留原因。另撰的新义项使用 10 亿以上的独立 ID，无须伪造来源。词头纠错通过 `redirects` 保留旧链接。显示次序由校订稿决定，不能用顺序号定位原始材料。

原始快照和编校底稿保存在受限目录和私有备份中，不能提交到仓库。一个可编译目录包含下列 UTF-8 文件。表格均以竖线分隔，省略可选字段表示继承该组首个来源的内容。

- `live.jsonl.gz` 是有效义项快照，`extra.jsonl.gz` 是可查词形快照。将待复核的资料按词头分批，放入 A 到 D 目录。每个三位数字编号的 JSON 数组与同名 `.out` 相配。语料例句的原文从 `public.lemma_examples` 按 ID 读取。
- `.out` 每行顺序为源义项 ID 列表、中文、英文、荷文释义、荷文例句、对应中文、词性、中文用法。归并时将代表 ID 放在逗号分隔的列表首位。撤下单条用 `源ID|!|中文理由`。禁止跨词头合并。
- `corrections*.tsv` 用代表 ID 修正上述七项。新增义项写入 `additions.tsv`，顺序为新 ID、词头 ID、插入位置和上述七项。`examples.tsv` 是义项 ID、例句 ID、例句和译文。
- `spelling.tsv` 是词头 ID、展示拼写和词头类型。`aliases.tsv` 是旧词头 ID、目标词头 ID 和目标义项 ID。`form-rules.tsv` 记录词形 ID、show 或 reject、理由。`form-labels.tsv` 覆盖词形标签。`form-additions.tsv` 是词头 ID、词形、中文标注。
- `corpus.tsv` 是语料例句 ID、词头 ID、中文译文。`expressions.tsv` 是表达 ID、词头 ID、荷文表达、中文、英文、荷文释义、荷文例句和例句译文。

- `supplements.tsv` 按补充词头 ID、规范拼写、类型、参考资料标题和 HTTPS 地址排列。补充词头 ID 从 10 亿起，不得占用原始词头 ID。补充词头仅接受 `word` 或 `proper`，不赋予项目分级。
- `articles.tsv` 按义项 ID 和冠词排列。仅给已核实的名词填 `de`、`het` 或 `de / het`。`readings.tsv` 按义项 ID 和该义项特有的拼写排列，例如河名 `IJzer`。
- `form-senses.tsv` 存放词头 ID、词形和义项 ID。只给有明确证据的词形加定位。`Belgen` 和 `belgen` 可以在同一词条分别定位。一个词形在同一词头下只能关联一个义项，必须是公开词形。一般变位无需填入。
- `phrases.tsv` 每行记录一个多词查询和目标义项 ID。仅收录校订过的搭配及用法片段。条目必须能在公开义项的例句或用法中解释，不能占用词头、已收拼写或词形。拼写忽略大小写，直引号与弯引号视为同一撇号。
- `phrase-glosses.tsv` 按原搭配、中文译义、英文译义、可选的荷语近义表达排列。中英文是整个搭配的译义。多种说法用分号分隔。编译时逐项核对搭配和译文，可用于反查的荷语表达仅进入搜索索引。
- `references.tsv` 按词头 ID、标题、HTTPS 地址和适用的义项 ID 列表排列。多个 ID 用逗号隔开，空列表表示词条级参考资料。资料只作考证，保留原始数据来源及其许可。
- `display-only.tsv` 按义项 ID、拼写排列。拼写必须同时登记在该义项的 `readings.tsv` 和所属词头的公开词形中。此类拼写仍显示在义项旁。单独查该拼写时不自动选中狭义用法，查询明确的搭配或义项链接时仍能定位。
- `base-forms.tsv` 按词头 ID、拼写排列。只允许引用同词头下 `form-additions.tsv` 已登记的拼写。用于标明经核实的基本形式，使其在多个词形共用一个拼写时排在普通变位之前。
- `relations.tsv` 每行依次为来源表名（`sense_relations` 或 `lemma_relations`）、原关系 ID、原起点 ID、原终点 ID、原类型、原置信度、核定起始义项 ID、核定目标义项 ID、核定类型、中文理由。原始两表中的有向记录都须覆盖，按来源表名和原关系 ID 唯一。保留时须绑定同一对词头下的两个可检索义项，类型用原类型或 `related`。义项表的保留关系应有反向记录。不展示时留空第七至九列，仍要给出理由。导入前对照原表快照，导入事务中的 `learner.check_relations` 会拒绝缺项或过期记录。

语言内容由编辑逐条判断，脚本执行归并、格式规范化、完整性检查和序列化。保留原审核状态和来源。新增、改写的译文不会自动标为人工终审。只在查证全称后才可解除未知缩写状态。

## 分阶段发布

先在恢复自当前线上快照的隔离数据库执行全部步骤。再次核对来源快照校验值和运行中的版本后，才在生产库导入未启用版次。准备回滚用的数据库、代码、环境配置和旧静态资源备份。

```bash
umask 077
python scripts/compile_learner_edition.py "$EDIT_DIR" --draft
python scripts/compile_learner_edition.py "$EDIT_DIR" --edition "$EDITION"
dir="$EDIT_DIR/$EDITION"
python scripts/build_learner_vectors.py "$dir/inputs.jsonl.gz" "$CACHE" "$dir/vectors.csv.gz"
```

检查草稿的 `issues.tsv` 和 `review.jsonl`。正式编译会拒绝未覆盖、重复、越界、错挂及不符合语言检查的记录。每次发布选用新的版次名。向量工具默认只检查缺口，真实调用需在有共享预算台账和合法服务配置的环境加入 `--execute`。只为模型和内容哈希尚无缓存的输入调用模型。维度为 1024，模型为 `text-embedding-v4`。预算不足或响应缺少可核实的用量时停止。不要新建台账绕开额度。

1. 首次部署按时间顺序执行 `supabase/migrations/` 下的 `20261215080000_learner_editions.sql`、`20261215110000_learner_references.sql`、`20261215124000_learner_phrase_glosses.sql`、`20261215134000_learner_relations.sql` 和 `20261215143000_learner_form_choices.sql`。已有部署只需应用相应的后续迁移。每份脚本分别使用 `psql --single-transaction -v ON_ERROR_STOP=1` 执行。确认服务角色拥有读取权限、不能写入学习版或切换版次。通过带 `ON_ERROR_STOP=1` 的 psql 导入解压后的 `edition.sql.gz`。导入包内含事务。新架构为已导入的词形与读法保留默认行为。早期未指定列名的 COPY 包只能配合原架构使用。要在新架构上重建旧内容，需补齐关系校订和词形配置并重新编译为独立版次。
2. 校验向量文件的校验和与行数。在同一事务中建立临时表 `incoming (like learner.vectors)`，通过 `COPY incoming FROM STDIN WITH (FORMAT csv)` 导入解压后的向量。逐一核对模型及该版非空 `text_hash` 集合，双向差集必须为空。调用 `insert into learner.vectors select * from incoming on conflict do nothing`，提交后更新统计信息。保留前几版的向量供回退使用。
3. 在管理角色的事务中运行 `select learner.activate('版次名')` 后回滚以验证一致性。将 `DATABASE_URL` 指向相同数据库的只读服务角色，执行 `python scripts/verify_learner_edition.py "$EDITION" --candidate`。该命令逐词查词、检查翻页和旧例句链接，并从数据库抽取实际向量核对。加 `--usage` 可额外验证 88 个词条的固定链接和关键释义，以及大小写、词形定位、同形词入口、搭配联想和已审核的关联义项。变动内容须同步复核相应测试用例。期间不调用外部模型。没有 `--candidate` 时验证当前启用版次。
4. 发布匹配的后端代码和前端静态资源。在事务中调用 `learner.activate` 并提交，将服务配置的 `SEARCH_INDEX_VERSION` 设为 `learner-v1`，重启服务。检查内部健康状态以及公网查词、详情、例句、联想和按意思找词。对照语义卡片和详情页中的义项 ID、三语字段及例句。
5. 需要回滚时调用同一函数激活上一有效版次，恢复匹配的环境配置与代码，重启并复验。回退到尚无关系审核记录的版本时必须同步恢复该版代码，否则关联查询将缺少结果。首次发布回到原始库时，事务内仅将本次版次的 `active` 改为 false，恢复 `search-v1`。原始库没有被学习版覆盖。不要直接删除线上词条或向量。

## 查询行为

- 词性由全部可展示义项按顺序去重得到。详情页通过 `pos_label_zh` 标出多词性词的每个义项。多页词条的总词性不随页码改变。
- 同形词、变位和历史误拼分别处理。准确词头优先，其他经审核的同形读法放在 `alternatives` 中。未确认的缩写仍可按原输入查询，不参加推荐和向量检索。词表原分级保留在 `project_level`，仅普通词将其用作前台的 `level`。
- 输入完整搭配的译义或已核实的近义说法时，查询会把对应义项放入候选集。命中时额外提供 `matched_phrase`，与 `matched_sense` 的词头释义分开。`matched_reason.phrase_match` 记录该次加分。该规则只做完整表达匹配，不以单个关键词推断整个搭配。
- 语义检索用原查询检索已发布中英译义的反向索引，将完全匹配的条目与向量近邻一起排序。模型的改写不替换原词匹配。相同译义、完整词组、中文短语提供有限加权。对于中文长描述和英语、荷兰语的多词描述，降低词频、分级和单个线索词的权重。连续命中释义中的实词短语可获得加分。带否定词的描述停用片段加权。保留原余弦相似度，额外分值记录在 `matched_reason.gloss_match`。结果链接的 `sense` 参数用于加载、定位并标记命中义项。
- 补充语料例句带有翻译，仍然属于词头级材料，不能当作已消歧例句。访问合并前的例句 URL 时，响应同时包含原请求 ID 和正式义项 ID。撤下的义项返回 404。
