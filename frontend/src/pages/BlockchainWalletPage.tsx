import ModuleStatusPage from '../components/ModuleStatusPage'

export default function BlockchainWalletPage() {
  return (
    <ModuleStatusPage
      title="Blockchain & Wallet Security · 区块链与钱包安全"
      subtitle="基于隔离测试链和专用测试钱包的授权机制安全验证（尚未接入后端）"
      plannedFeatures={[
        '隔离测试链与专用测试钱包管理（虚构资产，不涉及真实链上资产）',
        '钱包授权机制测试用例（Per permit / Permit2 / 多签 / 消息完整性等）',
        '测试交易模拟与链上状态核验',
        '测试数据标记与原始证据采集',
      ]}
      apiGaps={[
        '测试链、测试钱包与测试用例后端模型与迁移',
        'GET/POST /api/v1/wallet/chains：隔离测试链配置',
        'GET/POST /api/v1/wallet/accounts：专用测试钱包管理',
        'GET/POST /api/v1/wallet/cases：钱包安全测试用例',
        '钱包安全测试 Runner、隔离测试链接入与证据链',
      ]}
      note="后端尚无钱包、链或测试交易模型/API。当前页面不展示任何钱包余额、测试用例或链上状态。"
    />
  )
}
