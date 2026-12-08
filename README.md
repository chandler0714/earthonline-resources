# EarthOnline Resources

面向 EarthOnline 的社区资源资料库。只维护资源知识、证据、获取方式和数据规范；核心游戏代码独立维护。

每个资源记录有证据支持的直接收集、采集、挖掘、加工或原地观察方式。加工获取需写明原料、设备和条件。化学物质和矿物须记录组成，混合物和生物的组成未确定时可留空。

运行检查：

```sh
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests -v
python3 tools/validate.py
```

首版的名称和描述提供简中、英语、法语、西班牙语、日语和韩语。可用 `python3 tools/validate.py --mobile-v1` 检查六语完整性。稳定 ID 沿用原值。译文与科学事实一起进入固定提交审核，校验不授予发布权限。

`schema/resource.schema.json` 是结构契约。`resources/` 收录待科学审核的候选条目。结构校验检查格式与内部引用。来源必须支持具体主张，AI 无法核实的内容进入待补证状态。

`catalog/ecosystems.json` 给陆地、淡水和海洋生态提供稳定分类 ID；`catalog/resource-index.json` 将每个资源 ID 恰好登记一次，并可附多个生态标签。有依据的生物条目还可以标记生产者、消费者、碎屑食者和分解者。化学物质、矿物等跨生态资源可不指定生态标签。资源仍以稳定 ID 保存为独立 JSON，生态分类用于浏览和筛选，不代表资源一定出现在每颗星球的每个对应区域。新增资源时同时更新索引；校验器会拒绝漏登、重复 ID、未知生态标签及越界路径。首版资源覆盖缺口见 `catalog/coverage.md`。

贡献通过 PR：格式校验 → 证据核查与 AI 辅助审查 → 维护者审核 → 游戏所有者选择版本。审核分两档：图鉴级 `catalog_checked` 只核对名录身份和六语名称，可进入游戏图鉴；生态级 `evidence_checked` 逐项核对证据，才可用于世界生成与生态。标准见 `REVIEW.md`，`python3 tools/validate.py --catalog-tier` 检查全部条目至少达到图鉴级。AI 审核尚未连接外部模型，目前提供人工审核模板。数据合并不等于游戏启用；核心仓按固定提交和校验和导入经所有者批准的资源包。

资源的真实名称与成分是公共资料；游戏内仍按玩家认知过滤显示。具体世界分布、储量和玩法参数由核心规则决定，不在本仓贡献范围。

贡献者须有权提交内容。新贡献数据以 CC0-1.0 提供；引用资料与外部文献保留各自许可，不将其整篇复制进仓库。校验代码以 MIT 许可提供。

当前上传连接不具备工作流权限，自动检查模板保存在 `ci-templates/github-actions-validate.yml`，尚未启用远端自动校验。维护者可在具备相应权限后将其放入 `.github/workflows/validate.yml`，再启用必需状态检查。目前先执行本地校验和负责人审核。
