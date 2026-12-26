package com.android.camera;

import android.app.Activity;
import android.app.KeyguardManager;
import android.content.ContentValues;
import android.content.Intent;
import android.graphics.BitmapFactory;
import android.graphics.ImageFormat;
import android.graphics.drawable.GradientDrawable;
import android.hardware.camera2.*;
import android.media.Image;
import android.media.ImageReader;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.MediaStore;
import android.util.Log;
import android.view.*;
import android.widget.*;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.util.Arrays;

/** Fixed-size Samsung rear JPEG session. Never enlarge a smaller image. */
public final class HighRes extends Activity implements SurfaceHolder.Callback {
    private static final String TAG = "M30s48";
    private final Handler ui = new Handler(Looper.getMainLooper());
    private SurfaceView preview;
    private TextView status;
    private Button shutter;
    private CameraDevice camera;
    private CameraCaptureSession session;
    private ImageReader reader;
    private int generation, retries, rotation = 90;
    private boolean resumed, opening, taking, saving;
    private OrientationEventListener orientation;

    private static int dp(Activity a, int n) {
        return Math.round(n * a.getResources().getDisplayMetrics().density);
    }
    private static Button button(Activity a, String text) {
        Button b = new Button(a);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextColor(0xffffffff);
        b.setTextSize(15);
        GradientDrawable bg = new GradientDrawable();
        bg.setCornerRadius(dp(a,28));
        bg.setColor(0xe6272a30);
        bg.setStroke(dp(a,1),0x88ffffff);
        b.setBackground(bg);
        return b;
    }
    public static void attach(Activity a) {
        String action = a.getIntent().getAction();
        if (!"com.android.camera.CameraActivity".equals(a.getClass().getName())) return;
        if (!Intent.ACTION_MAIN.equals(action) && !MediaStore.INTENT_ACTION_STILL_IMAGE_CAMERA.equals(action)) return;
        if (a.getSystemService(KeyguardManager.class).isKeyguardLocked()) return;
        ViewGroup root = a.findViewById(android.R.id.content);
        if (root == null || root.findViewWithTag(TAG)!=null) return;
        Button b = button(a,"48 MP");
        b.setTag(TAG);
        b.setContentDescription("48 megapixel rear camera");
        b.setOnClickListener(v -> {
            if (!a.getSystemService(KeyguardManager.class).isKeyguardLocked())
                a.startActivity(new Intent(a,HighRes.class));
        });
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(dp(a,84),dp(a,44),
                Gravity.TOP|Gravity.END);
        lp.topMargin=dp(a,80);
        lp.setMarginEnd(dp(a,16));
        root.addView(b,lp);
    }
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        column.setGravity(Gravity.CENTER);
        column.setBackgroundColor(0xff0e1013);
        column.setOnApplyWindowInsetsListener((v,i)->{
            android.graphics.Insets safe=i.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout());
            v.setPadding(safe.left,safe.top,safe.right,safe.bottom);return i;
        });
        status = new TextView(this);
        status.setTextColor(0xffffffff);status.setTextSize(17);status.setGravity(Gravity.CENTER);
        column.addView(status,-1,dp(this,62));
        preview = new SurfaceView(this);
        preview.getHolder().setFixedSize(1440,1080);
        preview.getHolder().addCallback(this);
        int w = Math.min(getResources().getDisplayMetrics().widthPixels,
                (getResources().getDisplayMetrics().heightPixels-dp(this,230))*3/4);
        column.addView(preview,w,w*4/3);
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.CENTER);
        Button back=button(this,"Standard");back.setOnClickListener(v->finish());
        row.addView(back,dp(this,108),dp(this,50));
        shutter=button(this,"Take 48 MP photo");
        shutter.setEnabled(false);
        shutter.setOnClickListener(v->shoot());
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(dp(this,176),dp(this,56));
        lp.leftMargin=dp(this,16);row.addView(shutter,lp);
        column.addView(row,-1,dp(this,98));
        setContentView(column);
        orientation=new OrientationEventListener(this) {
            public void onOrientationChanged(int degrees) {
                if(degrees>=0) rotation=(90+90*((degrees+45)/90))%360;
            }
        };
    }
    public void surfaceCreated(SurfaceHolder h) { open(); }
    public void surfaceChanged(SurfaceHolder h,int format,int w,int height) { open(); }
    public void surfaceDestroyed(SurfaceHolder h) { close(); }
    @Override protected void onResume(){super.onResume();resumed=true;retries=0;orientation.enable();open();}
    @Override protected void onPause(){resumed=false;orientation.disable();close();super.onPause();}
    private void close(){
        generation++;
        opening=false;taking=false;
        shutter.setEnabled(false);
        if(session!=null){session.close();session=null;}
        if(camera!=null){camera.close();camera=null;}
        if(reader!=null){reader.close();reader=null;}
    }
    private void failed(int id,String reason) {
        if(id!=generation)return;
        Log.w(TAG,reason);
        close();
        status.setText("Camera unavailable");
        final int current=generation;
        if(resumed && retries++==0) ui.postDelayed(()->{if(current==generation)open();},1500);
    }
    private void open(){
        if(!resumed || opening || camera!=null || !preview.getHolder().getSurface().isValid())return;
        opening=true;
        final int id=++generation;
        status.setText("Opening rear camera…");
        try {
            // The M30s exposes 8000x6000 only in Samsung's picture table.
            // Legacy RenderScript usage keeps CameraService from rounding the JPEG to 1920x1080.
            reader=ImageReader.newInstance(8000,6000,ImageFormat.JPEG,2,0x100000L|3L);
            reader.setOnImageAvailableListener(r->receive(id,r),ui);
            getSystemService(CameraManager.class).openCamera("0",new CameraDevice.StateCallback(){
                public void onOpened(CameraDevice d){
                    if(id!=generation){d.close();return;}
                    camera=d;
                    try{
                        d.createCaptureSession(Arrays.asList(preview.getHolder().getSurface(),reader.getSurface()),
                            new CameraCaptureSession.StateCallback(){
                                public void onConfigureFailed(CameraCaptureSession s){failed(id,"Session rejected");}
                                public void onConfigured(CameraCaptureSession s){
                                    if(id!=generation){s.close();return;}
                                    session=s;opening=false;
                                    try{
                                        CaptureRequest.Builder p=d.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
                                        p.addTarget(preview.getHolder().getSurface());
                                        p.set(CaptureRequest.CONTROL_AF_MODE,CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE);
                                        s.setRepeatingRequest(p.build(),null,ui);
                                        status.setText("48 MP   ·   Main camera");
                                        shutter.setEnabled(!saving);
                                        Log.i(TAG,"Rear preview ready");
                                    } catch(Exception e){failed(id,e.toString());}
                                }
                            },ui);
                    }catch(Exception e){failed(id,e.toString());}
                }
                public void onError(CameraDevice d,int error){d.close();failed(id,"Device error "+error);}
                public void onDisconnected(CameraDevice d){d.close();failed(id,"Disconnected");}
            },ui);
        }catch(Exception e){failed(id,e.toString());}
    }
    private void shoot(){
        if(session==null || taking || saving)return;
        final int id=generation;
        taking=true;shutter.setEnabled(false);status.setText("Capturing…");
        try{
            CaptureRequest.Builder j=camera.createCaptureRequest(CameraDevice.TEMPLATE_STILL_CAPTURE);
            j.addTarget(reader.getSurface());
            j.set(CaptureRequest.JPEG_ORIENTATION,rotation);
            j.set(CaptureRequest.JPEG_QUALITY,(byte)95);
            session.capture(j.build(),new CameraCaptureSession.CaptureCallback(){
                public void onCaptureFailed(CameraCaptureSession s,CaptureRequest req,CaptureFailure f){
                    failed(id,"Capture failed "+f.getReason());
                }
            },ui);
            ui.postDelayed(()->{if(id==generation && taking)failed(id,"Timed out");},10000);
        }catch(Exception e){failed(id,e.toString());}
    }
    private void receive(int id,ImageReader r){
        if(id!=generation)return;
        final byte[] jpeg;
        try(Image image=r.acquireLatestImage()){
            if(image==null)return;
            ByteBuffer buffer=image.getPlanes()[0].getBuffer();
            jpeg=new byte[buffer.remaining()];buffer.get(jpeg);
        }catch(Exception e){failed(id,e.toString());return;}
        taking=false;saving=true;
        new Thread(()->{
            String message;
            try{message=save(jpeg);}catch(Exception e){Log.e(TAG,"Save failed",e);message="Could not save photo";}
            final String result=message;
            ui.post(()->{saving=false;if(resumed && session!=null){status.setText(result);shutter.setEnabled(true);}});
        },"Save48MP").start();
    }
    private String save(byte[] jpeg) throws Exception {
        BitmapFactory.Options o=new BitmapFactory.Options();o.inJustDecodeBounds=true;
        BitmapFactory.decodeByteArray(jpeg,0,jpeg.length,o);
        if(Math.max(o.outWidth,o.outHeight)!=8000 || Math.min(o.outWidth,o.outHeight)!=6000)
            return "48 MP unavailable · photo discarded";
        ContentValues v=new ContentValues();
        v.put(MediaStore.Images.Media.DISPLAY_NAME,"IMG_48MP_"+System.currentTimeMillis()+".jpg");
        v.put(MediaStore.Images.Media.MIME_TYPE,"image/jpeg");
        v.put(MediaStore.Images.Media.RELATIVE_PATH,"DCIM/Camera");
        v.put(MediaStore.Images.Media.IS_PENDING,1);
        Uri uri=getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI,v);
        if(uri==null)throw new java.io.IOException("No media entry");
        try{
            try(OutputStream out=getContentResolver().openOutputStream(uri)){out.write(jpeg);}
            v.clear();v.put(MediaStore.Images.Media.IS_PENDING,0);
            if(getContentResolver().update(uri,v,null,null)!=1)throw new java.io.IOException("Publish failed");
        }catch(Exception e){getContentResolver().delete(uri,null,null);throw e;}
        return "Saved   ·   8000 × 6000";
    }
}
