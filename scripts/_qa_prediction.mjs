// QA: role-aware prediction page with real DB players (backend must be running on 8000).
export default async function run(page) {
  const out = {}

  // Wait for the prediction page form to actually mount.
  await page.waitForFunction(
    () => !!document.querySelector('input[type="date"]'),
    undefined,
    { timeout: 60000 },
  )
  const pickerButton = () => page.locator('button[aria-label^="Player:"]').first()

  const pick = async (name) => {
    await pickerButton().click()
    const search = page.locator('input[type="search"]')
    await search.waitFor({ timeout: 15000 })
    await search.fill(name)
    await page
      .getByRole('option', { name: new RegExp(name, 'i') })
      .first()
      .waitFor({ timeout: 15000 })
    await page.getByRole('option', { name: new RegExp(name, 'i') }).first().click()
    await page.waitForTimeout(800)
  }

  const generate = async () => {
    await page.getByLabel(/format/i).selectOption('odi')
    await page.getByLabel(/match start date/i).fill('2027-01-15')
    const btn = page.locator('button[type="submit"]')
    await btn.waitFor({ timeout: 15000 })
    await page.waitForFunction(
      () => {
        const b = document.querySelector('button[type="submit"]')
        return !!b && !b.disabled
      },
      undefined,
      { timeout: 15000 },
    )
    await btn.click()
    await page.waitForFunction(
      () => /Prediction generated for/i.test(document.body.innerText),
      undefined,
      { timeout: 90000 },
    )
    await page.waitForTimeout(700)
  }

  // 1. Bowler
  await pick('Bumrah')
  await page.waitForTimeout(500)
  await page.locator('p', { hasText: /^Scenario:/ }).first().waitFor({ timeout: 10000 })
  out.scenarioAfterBowler = await page.locator('p', { hasText: /^Scenario:/ }).first().innerText()
  await generate()
  let body = await page.locator('body').innerText()
  out.bowler = {
    hasPredictedWicketsCard: /Predicted Wickets/i.test(body),
    hasNotAvailable: /Not available yet/i.test(body),
    hasSecondaryRuns: /Batting output only/i.test(body),
    hasRoleContext: /Role context/i.test(body),
    hasRunValue: /\d+\.\d+ runs/.test(body),
    hasWicketValue: /\d+\.\d+ wickets/.test(body),
  }
  out.bowlerText = body.replace(/\n+/g, ' | ').slice(0, 1400)
  await page.screenshot({ path: 'scripts/_qa_bowler.png', fullPage: true })

  // 2. Batter
  await pick('Kohli')
  await generate()
  body = await page.locator('body').innerText()
  out.batter = {
    hasPredictedRunsCard: /Predicted Runs/i.test(body),
    hasPredictedWicketsCard: /Predicted Wickets/i.test(body),
    hasNotAvailable: /Not available yet/i.test(body),
    hasRoleContext: /Role context/i.test(body),
    hasVerifiedRole: /Verified role/i.test(body),
    hasBatterRole: /Batter role/i.test(body),
  }
  await page.screenshot({ path: 'scripts/_qa_batter.png', fullPage: true })

  // 3. All-rounder
  await pick('Shakib')
  await generate()
  body = await page.locator('body').innerText()
  out.allRounder = {
    hasPredictedRunsCard: /Predicted Runs/i.test(body),
    hasPredictedWicketsCard: /Predicted Wickets/i.test(body),
    hasNotAvailable: /Not available yet/i.test(body),
    hasRoleContext: /Role context/i.test(body),
    hasAllRounderRole: /All-rounder role/i.test(body),
  }
  await page.screenshot({ path: 'scripts/_qa_allrounder.png', fullPage: true })

  return out
}
