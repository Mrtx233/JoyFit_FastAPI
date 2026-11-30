import { beforeEach, describe, expect, it, vi } from 'vitest'
import { requestData } from './http'
import { changePassword, getCurrentStore, getProfile, updateProfile } from './profile'
import type { ProfilePatch } from './profile'
import { makeStore } from '../components/public/fixtures'

vi.mock('./http', async (importOriginal) => ({
  ...(await importOriginal<{ ApiError: new (status: number, message?: string) => Error }>()),
  requestData: vi.fn(),
}))

beforeEach(() => vi.mocked(requestData).mockReset())

const profile = {
  profileId: 3,
  userId: 7,
  level: null,
  gender: 1,
  birthday: '1990-01-02',
  heightCm: 170.5,
  weightKg: 65,
  avatarUrl: null,
  intro: '合成简介',
  createTime: '2026-11-29T02:00:00Z',
  joinTime: null,
  expireDate: null,
}
const user = {
  userId: 7,
  roleId: 3,
  username: 'member_a',
  realName: '合成会员',
  phone: '13800138000',
  status: 1,
}

describe('本人资料接口投影', () => {
  it('读取本人profile允许明确的null档案', async () => {
    vi.mocked(requestData).mockResolvedValueOnce(null)
    await expect(getProfile()).resolves.toBeNull()
    expect(requestData).toHaveBeenCalledWith({
      url: '/me/profile',
      method: 'GET',
      signal: undefined,
    })
  })

  it('严格解析profile和当前门店，不保留扩展字段', async () => {
    vi.mocked(requestData)
      .mockResolvedValueOnce({ ...profile, privateValue: 'not returned' })
      .mockResolvedValueOnce({ ...makeStore(), privateValue: 'not returned' })
    expect(await getProfile()).toEqual(profile)
    expect(await getCurrentStore()).toEqual(makeStore())
  })

  it('仅发送白名单内实际提供的PATCH字段，显式null仍保留', async () => {
    vi.mocked(requestData).mockResolvedValueOnce({
      user,
      profile: { ...profile, avatarUrl: null },
      reauthRequired: false,
      secret: 'never projected',
    })
    const result = await updateProfile({
      phone: null,
      avatarUrl: null,
      toString: 'bad',
    } as unknown as ProfilePatch)
    expect(result).toEqual({
      user,
      profile: { ...profile, avatarUrl: null },
      reauthRequired: false,
    })
    expect(requestData).toHaveBeenCalledWith({
      url: '/me/profile',
      method: 'PATCH',
      data: { phone: null, avatarUrl: null },
      signal: undefined,
    })
  })

  it('用户名变化返回reauth要求时按安全用户解析', async () => {
    vi.mocked(requestData).mockResolvedValueOnce({
      user: { ...user, username: 'new_member' },
      profile,
      reauthRequired: true,
    })
    await expect(updateProfile({ username: 'new_member' })).resolves.toMatchObject({
      user: { username: 'new_member' },
      reauthRequired: true,
    })
  })

  it('密码请求只发三项专用字段并要求重新登录', async () => {
    vi.mocked(requestData).mockResolvedValueOnce({ reauthRequired: true })
    await expect(
      changePassword({
        oldPassword: 'old password',
        newPassword: 'new pass',
        confirmNewPassword: 'new pass',
      }),
    ).resolves.toEqual({ reauthRequired: true })
    expect(requestData).toHaveBeenCalledWith({
      url: '/me/password',
      method: 'PUT',
      data: {
        oldPassword: 'old password',
        newPassword: 'new pass',
        confirmNewPassword: 'new pass',
      },
      signal: undefined,
    })
  })

  it.each([
    { ...profile, userId: 8 },
    { ...profile, gender: '1' },
  ])('拒绝与本人不符或类型错误的资料：%o', async (value) => {
    vi.mocked(requestData).mockResolvedValueOnce(value)
    await expect(getProfile(undefined, 7)).rejects.toThrow('个人资料响应不符合API契约')
  })
})
