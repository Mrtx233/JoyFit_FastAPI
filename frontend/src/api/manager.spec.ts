import { beforeEach, describe, expect, it, vi } from 'vitest'
import { requestData } from './http'
import {
  getManagerPeople,
  getManagerPeopleCounts,
  getManagerStore,
  updateManagerMembership,
  updateManagerStore,
} from './manager'
import type { ManagerStorePatch, MembershipUpdate } from './manager'
import { makeStore, pageOf } from '../components/public/fixtures'

vi.mock('./http', async (original) => ({
  ...(await original<{ ApiError: new (status: number, message?: string) => Error }>()),
  requestData: vi.fn(),
}))

const person = {
  userId: 4,
  roleId: 3,
  username: 'synthetic_member',
  realName: '合成会员',
  phone: null,
  status: 1,
  level: 1,
  avatarUrl: null,
  joinTime: '2026-11-30T09:00:00+08:00',
  expireDate: '2027-11-30',
}
beforeEach(() => vi.mocked(requestData).mockReset())

describe('店长本店资料及人员API', () => {
  it('本店资料读取不带可操纵的storeId并投影安全字段', async () => {
    vi.mocked(requestData).mockResolvedValue({ ...makeStore(), privateValue: 'not-projected' })
    const signal = new AbortController().signal
    expect(await getManagerStore(signal)).toEqual(makeStore())
    expect(requestData).toHaveBeenCalledWith({ url: '/manager/store', method: 'GET', signal })
  })

  it('门店PATCH只提交实际提供的允许字段并保留显式清空', async () => {
    vi.mocked(requestData).mockResolvedValue(makeStore())
    await updateManagerStore({
      address: null,
      storeImageUrl: null,
      storeLng: null,
      storeLat: null,
      provinceId: 9,
      storeId: 2,
      status: 0,
    } as ManagerStorePatch)
    expect(requestData).toHaveBeenCalledWith({
      url: '/manager/store',
      method: 'PATCH',
      data: { address: null, storeImageUrl: null, storeLng: null, storeLat: null },
      signal: undefined,
    })
  })

  it('人员分页投影最小字段并只发送角色/状态分页条件', async () => {
    vi.mocked(requestData).mockResolvedValue(
      pageOf([{ ...person, password: 'not-projected', authVersion: 100 }], 2, 11, 10),
    )
    const signal = new AbortController().signal
    const result = await getManagerPeople({
      page: 2,
      size: 10,
      roleId: 3,
      status: 'all',
      signal,
      storeId: 2,
      userId: 5,
    } as Parameters<typeof getManagerPeople>[0])
    expect(result).toEqual(pageOf([person], 2, 11, 10))
    expect(requestData).toHaveBeenCalledWith({
      url: '/manager/store/users',
      method: 'GET',
      params: { page: 2, size: 10, roleId: 3, status: 'all' },
      signal,
    })
  })

  it('角色未筛选时不发送roleId，null档案和停用教练仍可读取', async () => {
    const coach = { ...person, roleId: 4, status: 0, level: null, joinTime: null, expireDate: null }
    vi.mocked(requestData).mockResolvedValue(pageOf([coach]))
    expect(await getManagerPeople({ page: 1, size: 10, status: '0' })).toEqual(pageOf([coach]))
    expect(requestData).toHaveBeenCalledWith({
      url: '/manager/store/users',
      method: 'GET',
      params: { page: 1, size: 10, status: '0' },
      signal: undefined,
    })
  })

  it('人数按所选状态获取并拒绝不一致合计', async () => {
    const counts = { total: 12, members: 11, coaches: 1 }
    vi.mocked(requestData)
      .mockResolvedValueOnce({ ...counts, privateValue: 'not-projected' })
      .mockResolvedValueOnce({ total: 12, members: 12, coaches: 1 })
    expect(await getManagerPeopleCounts('all')).toEqual(counts)
    expect(requestData).toHaveBeenNthCalledWith(1, {
      url: '/manager/store/user-counts',
      method: 'GET',
      params: { status: 'all' },
      signal: undefined,
    })
    await expect(getManagerPeopleCounts('all')).rejects.toThrow('本店业务响应不符合API契约')
  })

  it.each([
    { ...pageOf([]), total: -1 },
    { ...pageOf([]), totalPages: 1 },
    { ...pageOf([person]), page: 2 },
    { ...pageOf([person]), size: 20 },
    pageOf([{ ...person, roleId: 2 }]),
    pageOf([{ ...person, userId: '4' }]),
    pageOf([{ ...person, status: 2 }]),
    pageOf([{ ...person, level: -1 }]),
    pageOf([{ ...person, phone: 123 }]),
    pageOf([{ ...person, joinTime: '2026-11-30' }]),
    pageOf([{ ...person, joinTime: '2026-11-30T09:00:00' }]),
    pageOf([{ ...person, expireDate: '2026-02-31' }]),
  ])('拒绝损坏分页或人员字段', async (response) => {
    vi.mocked(requestData).mockResolvedValue(response)
    await expect(getManagerPeople({ page: 1, size: 10, status: '1' })).rejects.toThrow(
      '本店业务响应不符合API契约',
    )
  })
})

describe('本店会员期限API', () => {
  it('PUT只发送开卡时间/到期日，清空和目标身份均保留', async () => {
    vi.mocked(requestData).mockResolvedValue({
      userId: 4,
      joinTime: null,
      expireDate: null,
      level: 9,
    })
    const signal = new AbortController().signal
    expect(
      await updateManagerMembership(
        4,
        {
          joinTime: null,
          expireDate: null,
          level: 9,
          password: 'not-sent',
          roleId: 1,
        } as MembershipUpdate,
        signal,
      ),
    ).toEqual({ userId: 4, joinTime: null, expireDate: null })
    expect(requestData).toHaveBeenCalledWith({
      url: '/manager/members/4/membership',
      method: 'PUT',
      data: { joinTime: null, expireDate: null },
      signal,
    })
  })

  it('保留上海时间和日期，不用本机时区转换', async () => {
    const { joinTime, expireDate } = person
    vi.mocked(requestData).mockResolvedValue({ userId: 4, joinTime, expireDate })
    expect(await updateManagerMembership(4, { joinTime, expireDate })).toEqual({
      userId: 4,
      joinTime,
      expireDate,
    })
  })

  it.each([
    { userId: 5, joinTime: null, expireDate: null },
    { userId: 4, joinTime: '1', expireDate: null },
    { userId: 4, joinTime: null, expireDate: '2026-02-31' },
    { userId: 4, joinTime: null },
  ])('拒绝错误目标或期限字段', async (response) => {
    vi.mocked(requestData).mockResolvedValue(response)
    await expect(updateManagerMembership(4, { joinTime: null, expireDate: null })).rejects.toThrow(
      '本店业务响应不符合API契约',
    )
  })

  it.each([0, -1, NaN, Infinity, 1.5])('非法会员编号%s不触发请求', async (userId) => {
    await expect(
      updateManagerMembership(userId, { joinTime: null, expireDate: null }),
    ).rejects.toThrow('会员编号无效')
    expect(requestData).not.toHaveBeenCalled()
  })
})
