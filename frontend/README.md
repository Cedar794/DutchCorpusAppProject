# Woordhuis · React 词典界面

React 19 + Tailwind CSS v4 + Vite。液态玻璃控件使用 MIT 授权的 Liquid Glass UI 原版 WebGL2 引擎；来源、固定版本与许可证见 `src/components/liquid-glass/UPSTREAM.md`。浏览器不支持 WebGL2 时自动使用 CSS 磨砂控件；遵循系统减少动态效果偏好。

## 开发和构建

要求 Node.js 22.12+（本次使用 24.14）。

```sh
cd frontend
npm ci
npm run dev
# 类型检查、构建，再将带内容哈希的产物发布到现有 Nginx 静态目录
npm run build:site
```

开发服务仅绑定 127.0.0.1，默认代理 API 到 https://nederlands.com.cn。
可以设置 `API_PROXY=http://127.0.0.1:8799 npm run dev` 使用 `api-contract/mock_server.py`；mock 只覆盖已有录制场景。
**默认开发模式调用真实后端，显式提交按意思找词会消耗现有模型预算。**

`src/App.jsx`：页面、玻璃查询控件、联想及可访问性交互。
`src/useDictionary.js`：请求取消、模式、路由、缓存、限流冷却、分页。
`src/Results.jsx`：React 词条、译义、例句、分级、词形和许可展示。
`src/styles.css`：响应式布局与正文样式。
`site/`：可直接部署的构建输出，随代码提交；线上不运行 Node/Vite 服务。
旧 API 控制台文件保留供回归测试，用户页面不再加载。

## 查询约束

首页只有查询框与「查词 / 按意思找词」模式切换。联想有 320ms 防抖、1100ms 请求间隔、32 项内存缓存、取消过时响应和中文输入法保护；支持键盘、鼠标和触屏。

模型仅在显式提交语义查询时调用；刷新语义地址或切换模式不调用模型，后退优先恢复 12 项内存快照。HTTP 429 遵循 Retry-After，不自动重试。单 IP 限流与 1 元模型预算仍由现有后端执行，前端不保存密钥。

词条保留中、荷、英释义，显示例句及已有译文、项目分级。学习版按义项显示词性、冠词与异写。补充词条标为未分级。同一拼写还可用作其他词的变位时，词头下提供跳转。查询明确对应某个义项时，页面会定位并标出这个义项。输入搭配的开头可看到多个完整搭配。选中后显示所属词头和匹配义项，搭配不进入词形列表。查词和按意思找词均区分搭配译义与单词释义。链接保存 `sense` 和 `phrase`，页面只展示服务端确认属于该义项的搭配。

`src/wordForms.js` 将复数、过去式和过去分词列在词头下。同一词形兼有几个语法作用时一起显示，展开栏只列剩余词形。使用 `node --test tests/test_word_forms.mjs` 在仓库根目录运行词形显示测试。

缺失的例句语言不会生成空标签。更多释义、例句、词形、表达及语料显式分页；来源与许可渐进展开。所有数据通过 React 文本渲染。

线上：https://nederlands.com.cn/；原 IPv4 入口继续可用。部署说明见 `../docs/cloud-migration.md`。
