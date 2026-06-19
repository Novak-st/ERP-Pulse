<script setup lang="ts">
import { ref } from "vue"
import { useRouter } from "vue-router"

import pulseLogoUrl from "@/assets/brand/pulse_logo_no_fon.png"
import { moduleHomePath } from "@/router/access"
import { useAuthStore } from "@/stores/auth"

const auth = useAuthStore()
const router = useRouter()

const username = ref("")
const password = ref("")
const errorMessage = ref("")

async function submit() {
  errorMessage.value = ""
  try {
    await auth.login(username.value.trim(), password.value)
    await router.push(moduleHomePath(auth.moduleAccess, auth.currentUser?.roles ?? auth.currentUser?.role))
  } catch {
    errorMessage.value = "Не удалось войти. Проверьте логин и пароль."
  }
}
</script>

<template>
  <v-main class="login-screen">
    <section class="login-panel">
      <div class="login-intro">
        <div class="brand-line">
          <img class="brand-logo" :src="pulseLogoUrl" alt="Pulse ERP" />
        </div>
        <h1>Вход в рабочий контур</h1>
        <p>Диспетчер управляет заказами и складом, сотрудник видит свои производственные задачи.</p>
      </div>

      <v-card class="login-card">
        <v-card-title>Авторизация</v-card-title>
        <v-card-text>
          <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact" class="mb-4">
            {{ errorMessage }}
          </v-alert>

          <v-form @submit.prevent="submit">
            <v-text-field
              v-model="username"
              autocomplete="username"
              label="Логин"
              prepend-inner-icon="mdi-account-outline"
            />
            <v-text-field
              v-model="password"
              autocomplete="current-password"
              label="Пароль"
              prepend-inner-icon="mdi-lock-outline"
              type="password"
            />
            <v-btn
              block
              color="primary"
              :loading="auth.isLoading"
              prepend-icon="mdi-login"
              type="submit"
            >
              Войти
            </v-btn>
          </v-form>
        </v-card-text>
      </v-card>
    </section>
  </v-main>
</template>

<style scoped>
.login-screen {
  min-height: 100vh;
  background: var(--erp-background);
}

.login-panel {
  display: grid;
  grid-template-columns: minmax(280px, 1fr) minmax(320px, 420px);
  gap: 28px;
  align-items: center;
  width: min(980px, calc(100% - 32px));
  min-height: 100vh;
  margin: 0 auto;
}

.brand-line {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 20px;
  color: var(--erp-foreground);
  font-weight: 700;
}

.brand-logo {
  display: block;
  width: min(360px, 100%);
  height: 116px;
  object-fit: contain;
  object-position: left center;
}

.login-intro h1 {
  max-width: 520px;
  margin: 0;
  color: var(--erp-foreground);
  font-size: 34px;
  line-height: 1.12;
}

.login-intro p {
  max-width: 520px;
  margin: 14px 0 0;
  color: var(--erp-muted);
  font-size: 16px;
}

.login-card {
  border: 1px solid var(--erp-border);
  border-top: 3px solid var(--erp-brand);
}

@media (max-width: 760px) {
  .login-panel {
    grid-template-columns: 1fr;
    align-content: center;
    gap: 18px;
  }

  .login-intro h1 {
    font-size: 26px;
  }
}
</style>
