package com.bubbletreehouse.app;

import android.graphics.Bitmap;
import android.test.ActivityInstrumentationTestCase2;
import android.view.View;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.TextView;
import java.io.File;
import java.io.FileOutputStream;
import java.util.concurrent.Callable;

/** Real emulator test: login, two turns, history, profile, subscription and delete. */
@SuppressWarnings("deprecation")
public class AppFlowTest extends ActivityInstrumentationTestCase2<MainActivity> {
    public AppFlowTest() { super(MainActivity.class); }
    private MainActivity activity;

    private void ui(Runnable action) { getInstrumentation().runOnMainSync(action); }
    private void click(int id) { ui(() -> activity.findViewById(id).performClick()); }
    private void await(Callable<Boolean> condition) throws Exception {
        for (int i = 0; i < 120; i++) {
            final boolean[] done = {false};
            ui(() -> { try { done[0] = condition.call(); } catch (Exception ignored) {} });
            if (done[0]) return;
            Thread.sleep(150);
        }
        fail("Timed out waiting for UI");
    }
    private void screenshot(String name) throws Exception {
        getInstrumentation().waitForIdleSync();
        // Wait for the rendered Surface frame, not merely the UI message queue.
        Thread.sleep(400);
        Bitmap bitmap = getInstrumentation().getUiAutomation().takeScreenshot();
        assertNotNull(bitmap);
        if (android.os.Build.VERSION.SDK_INT >= 29) {
            android.content.ContentValues values = new android.content.ContentValues();
            values.put(android.provider.MediaStore.Images.Media.DISPLAY_NAME, name + ".png");
            values.put(android.provider.MediaStore.Images.Media.MIME_TYPE, "image/png");
            values.put(android.provider.MediaStore.Images.Media.RELATIVE_PATH, "Pictures/BubbleTreehouse");
            android.net.Uri uri = activity.getContentResolver().insert(
                android.provider.MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values);
            assertNotNull(uri);
            try (java.io.OutputStream output = activity.getContentResolver().openOutputStream(uri)) {
                bitmap.compress(Bitmap.CompressFormat.PNG, 100, output);
            }
        } else {
            File file = new File(activity.getExternalFilesDir(null), name + ".png");
            try (FileOutputStream output = new FileOutputStream(file)) {
                bitmap.compress(Bitmap.CompressFormat.PNG, 100, output);
            }
        }
        bitmap.recycle();
    }
    private String status() {
        return ((TextView)activity.findViewById(R.id.chat_status)).getText().toString();
    }
    private void menu(int id) { click(R.id.menu_button); click(id); }

    public void testCompleteDemoFlow() throws Exception {
        activity = getActivity();
        await(() -> activity.findViewById(R.id.enter_demo) != null);
        screenshot("01-login");
        ui(() -> {
            ((EditText)activity.findViewById(R.id.server_url)).setText("http://10.0.2.2:8000");
            ((CheckBox)activity.findViewById(R.id.consent)).setChecked(true);
        });
        click(R.id.enter_demo);
        await(() -> activity.findViewById(R.id.message_input) != null && activity.findViewById(R.id.send_button).isEnabled());
        ui(() -> ((EditText)activity.findViewById(R.id.message_input)).setText("我最近考试压力很大"));
        click(R.id.send_button);
        await(() -> status().contains("关键词"));
        ui(() -> ((EditText)activity.findViewById(R.id.message_input)).setText("你能继续听我说吗"));
        click(R.id.send_button);
        await(() -> activity.findViewById(R.id.send_button).isEnabled() && status().contains("关键词"));
        screenshot("02-chat");
        click(R.id.menu_button);
        screenshot("03-menu");
        click(R.id.nav_history);
        await(() -> activity.findViewById(R.id.open_history) != null && activity.findViewById(R.id.menu_button).isEnabled());
        screenshot("04-history");
        click(R.id.open_history);
        await(() -> activity.findViewById(R.id.message_input) != null && activity.findViewById(R.id.send_button).isEnabled());
        menu(R.id.nav_profile);
        await(() -> activity.findViewById(R.id.profile_server) != null);
        screenshot("05-profile");
        menu(R.id.nav_subscription);
        await(() -> ((TextView)activity.findViewById(R.id.page_title)).getText().toString().equals("订阅服务")
            && activity.findViewById(R.id.drawer).getVisibility() == View.GONE);
        screenshot("06-subscription");
        menu(R.id.nav_history);
        await(() -> activity.findViewById(R.id.delete_history) != null && activity.findViewById(R.id.menu_button).isEnabled());
        click(R.id.delete_history);
        getInstrumentation().waitForIdleSync();
        android.view.accessibility.AccessibilityNodeInfo root =
            getInstrumentation().getUiAutomation().getRootInActiveWindow();
        assertNotNull(root);
        boolean deleted = false;
        for (android.view.accessibility.AccessibilityNodeInfo node : root.findAccessibilityNodeInfosByText("删除")) {
            if ("删除".contentEquals(node.getText()) && node.isClickable()) {
                deleted = node.performAction(android.view.accessibility.AccessibilityNodeInfo.ACTION_CLICK);
                break;
            }
        }
        assertTrue("Delete confirmation is clickable", deleted);
        await(() -> activity.findViewById(R.id.delete_history) == null);
    }
}
