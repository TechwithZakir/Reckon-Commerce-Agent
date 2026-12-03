import { config } from '@vue/test-utils'

const t = (message, replace) =>
  replace ? message.replace(/{(\d+)}/g, (m, i) => replace[i] ?? m) : message

globalThis.__ = t
config.global.mocks = { __: t }
