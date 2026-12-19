package dev.automata.app.ui.main

import androidx.activity.ComponentActivity
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithText
import dev.automata.app.ui.theme.AutomataTheme
import org.junit.Before
import org.junit.Rule
import org.junit.Test

/** UI tests for [ConnectScreen]. */
class MainScreenTest {

    @get:Rule val composeTestRule = createAndroidComposeRule<ComponentActivity>()

    @Before
    fun setup() {
        composeTestRule.setContent {
            AutomataTheme {
                ConnectScreen(
                    existing = null,
                    recentHosts = emptyList(),
                    onConnected = { _, _ -> },
                    onCancel = null,
                )
            }
        }
    }

    @Test
    fun connectScreen_rendersControls() {
        composeTestRule.onNodeWithText("Connect to PC").assertExists()
    }
}
