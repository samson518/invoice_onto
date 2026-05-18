import { theme } from "antd"

export interface AppThemeConfig {
  name: string
  label: string
  algorithm: typeof theme.defaultAlgorithm
  token: Record<string, string | number>
  components?: Record<string, Record<string, string | number>>
  sidebarBg: string
  sidebarText: string
  headerBg: string
}

export const themeConfigs: Record<string, AppThemeConfig> = {
  professional: {
    name: "professional",
    label: "专业蓝",
    algorithm: theme.defaultAlgorithm,
    token: {
      colorPrimary: "#1677ff",
      colorBgContainer: "#f5f7fa",
      colorBgLayout: "#f0f2f5",
      colorText: "#1f1f1f",
      borderRadius: 8,
      fontFamily:
        '-apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif',
    },
    components: {
      Button: { colorPrimary: "#1677ff" },
      Menu: { itemBg: "transparent" },
    },
    sidebarBg: "#001529",
    sidebarText: "#ffffffd9",
    headerBg: "#ffffff",
  },
  dark: {
    name: "dark",
    label: "暗夜黑",
    algorithm: theme.darkAlgorithm,
    token: {
      colorPrimary: "#4a9eff",
      colorBgContainer: "#1f1f1f",
      colorBgLayout: "#141414",
      colorText: "#e0e0e0",
      borderRadius: 8,
    },
    components: {
      Button: { colorPrimary: "#4a9eff" },
    },
    sidebarBg: "#0d0d0d",
    sidebarText: "#e0e0e0",
    headerBg: "#1a1a1a",
  },
  light: {
    name: "light",
    label: "简约白",
    algorithm: theme.defaultAlgorithm,
    token: {
      colorPrimary: "#546e7a",
      colorBgContainer: "#ffffff",
      colorBgLayout: "#fafafa",
      colorText: "#37474f",
      borderRadius: 8,
    },
    components: {
      Button: { colorPrimary: "#546e7a" },
    },
    sidebarBg: "#ffffff",
    sidebarText: "#37474f",
    headerBg: "#ffffff",
  },
}
