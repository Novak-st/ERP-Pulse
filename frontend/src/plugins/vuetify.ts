import { createVuetify } from "vuetify"

export const vuetify = createVuetify({
  theme: {
    defaultTheme: "erpPulseLight",
    themes: {
      erpPulseLight: {
        dark: false,
        colors: {
          background: "#fafafa",
          surface: "#ffffff",
          primary: "#961618",
          secondary: "#52525b",
          success: "#15803d",
          warning: "#b45309",
          error: "#dc2626",
          info: "#2563eb",
        },
      },
      erpPulseDark: {
        dark: true,
        colors: {
          background: "#1e1e1e",
          surface: "#262626",
          primary: "#d64b52",
          secondary: "#9f9f9f",
          success: "#63d18a",
          warning: "#f5bf5a",
          error: "#ff7a7a",
          info: "#7fb4ff",
        },
      },
    },
  },
  defaults: {
    VBtn: {
      rounded: "sm",
      variant: "flat",
      height: 36,
    },
    VCard: {
      rounded: "sm",
      variant: "flat",
    },
    VTextField: {
      density: "compact",
      variant: "outlined",
    },
    VSelect: {
      density: "compact",
      variant: "outlined",
    },
    VTextarea: {
      density: "compact",
      variant: "outlined",
    },
    VTable: {
      density: "compact",
    },
    VTabs: {
      density: "compact",
    },
    VNavigationDrawer: {
      scrim: true,
    },
  },
})
