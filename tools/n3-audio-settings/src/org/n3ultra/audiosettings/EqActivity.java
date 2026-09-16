package org.n3ultra.audiosettings;
import android.app.Activity;
import android.os.Bundle;
import android.content.Intent;
import android.widget.Toast;
/** Compatibility shortcut for existing Settings and tile links. */
public class EqActivity extends Activity {
    @Override public void onCreate(Bundle state){super.onCreate(state);try{startActivity(new Intent().setClassName("org.n3ultra.equalizer","org.n3ultra.equalizer.EqualizerActivity"));}catch(Exception e){Toast.makeText(this,"Equalizer app is unavailable",Toast.LENGTH_LONG).show();}finish();}
}
