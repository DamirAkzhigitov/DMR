import type { AppModule } from '@/shared/module'
import { accountModule } from './account'
import { competitionModule } from './competition'
import { dashboardModule } from './dashboard'
import { profileModule } from './profile'
import { tradingModule } from './trading'

export const modules: AppModule[] = [
  dashboardModule,
  tradingModule,
  competitionModule,
  profileModule,
  accountModule,
]
