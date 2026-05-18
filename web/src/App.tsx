import { ConfigProvider } from "antd"
import zhCN from "antd/locale/zh_CN"
import { useThemeStore } from "./store/themeStore"
import { themeConfigs } from "./theme/themes"
import { AppLayout } from "./components/Layout/AppLayout"

const App: React.FC = () => {
  const themeName = useThemeStore((s) => s.theme)
  const config = themeConfigs[themeName]

  return (
    <ConfigProvider
      locale={zhCN}
      theme={{
        algorithm: config.algorithm,
        token: config.token as Parameters<typeof ConfigProvider>[0]["theme"] extends { token?: infer T } ? T : never,
        components: config.components as Parameters<typeof ConfigProvider>[0]["theme"] extends { components?: infer C } ? C : never,
      }}
    >
      <AppLayout />
    </ConfigProvider>
  )
}

export default App
