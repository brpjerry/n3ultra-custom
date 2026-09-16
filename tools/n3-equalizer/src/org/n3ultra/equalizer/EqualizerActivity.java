package org.n3ultra.equalizer;

import android.app.*;
import android.content.*;
import android.graphics.*;
import android.net.Uri;
import android.os.*;
import android.provider.DocumentsContract;
import android.text.*;
import android.view.*;
import android.widget.*;
import org.json.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;

public class EqualizerActivity extends Activity {
    final Handler main=new Handler(Looper.getMainLooper());
    final ExecutorService documents=Executors.newSingleThreadExecutor();
    EqClient client;JSONObject state=new JSONObject(),draft;EqModel model;int scope,graphRevision;
    boolean resumed,refreshing,dirty,saving;String query="",exportText="",exportName="",libraryRevision="";
    final List<String> names=new ArrayList<>(),visible=new ArrayList<>();
    LinearLayout editor,filterRows;ScrollView editorScroll;TextView libraryError,effective;Switch enabled;SearchView search;MenuItem searchItem;ListView library;BaseAdapter adapter;Graph graph;
    final Runnable poll=new Runnable(){public void run(){if(!resumed)return;if(draft==null)refresh();else if(client.remote!=null) client.call(json("op","state"),(r,e)->{if(e==null){boolean changed=state.optBoolean("headroom",true)!=r.optBoolean("headroom",true);state=r;if(changed)refreshGraph();}});main.postDelayed(this,2000);}};
    final List<BandRow> bandRows=new ArrayList<>();
    JSONArray restoredInputs;BandRow changedRow;Button addBand;int inputRevision;
    final Runnable validateFields=()->validateRows(null,-1,false);
    interface Result {void accept(JSONObject value) throws Exception;}
    interface Input {void accept(String value) throws Exception;}
    static JSONObject json(Object... pairs){JSONObject object=new JSONObject();try{for(int i=0;i<pairs.length;i+=2)object.put((String)pairs[i],pairs[i+1]);}catch(Exception e){throw new IllegalArgumentException(e);}return object;}
    JSONObject fileRequest(String op,String file){return json("op",op,"file",file,"directory",state.optString("directory"));}
    void request(JSONObject request,Result done){client.call(request,(result,error)->{if(isDestroyed())return;if(error!=null){showError(error);return;}try{done.accept(result);}catch(Exception e){showError(e.getMessage());}});}
    int dp(int n){return (int)(getResources().getDisplayMetrics().density*n+.5f);}
    TextView text(String s){TextView t=new TextView(this);t.setText(s);t.setTextSize(15);t.setPadding(dp(12),dp(8),dp(12),dp(8));return t;}
    Button button(String title,Runnable action){Button b=new Button(this);b.setText(title);b.setAllCaps(false);b.setMinHeight(dp(48));b.setStateListAnimator(null);android.util.TypedValue background=new android.util.TypedValue();getTheme().resolveAttribute(android.R.attr.selectableItemBackground,background,true);b.setBackgroundResource(background.resourceId);b.setPadding(dp(16),dp(8),dp(16),dp(8));b.setSoundEffectsEnabled(false);b.setOnClickListener(v->action.run());return b;}
    LinearLayout column(){LinearLayout box=new LinearLayout(this);box.setOrientation(1);return box;}
    void silent(View view){view.setSoundEffectsEnabled(false);if(view instanceof ViewGroup)for(int i=0;i<((ViewGroup)view).getChildCount();i++)silent(((ViewGroup)view).getChildAt(i));}
    void showError(String value){new AlertDialog.Builder(this).setTitle("Equalizer").setMessage(value).setPositiveButton("OK",null).show();}
    void toast(String value){Toast.makeText(this,value,Toast.LENGTH_LONG).show();}
    @Override public void onCreate(Bundle saved){super.onCreate(saved);client=new EqClient(this,()->{if(draft==null)refresh();else {refreshGraph();if(dirty)scheduleValidation();}});
        if(saved!=null)try{query=saved.getString("query","");state=new JSONObject(saved.getString("state","{}"));if(saved.containsKey("draft")){draft=new JSONObject(saved.getString("draft"));model=EqModel.read(saved.getString("model"));scope=saved.getInt("scope");dirty=saved.getBoolean("dirty");restoredInputs=new JSONArray(saved.getString("bandInputs","[]"));}}catch(Exception e){draft=null;}
        render();client.connect();}
    @Override protected void onResume(){super.onResume();resumed=true;main.post(poll);}
    @Override protected void onPause(){resumed=false;main.removeCallbacks(poll);super.onPause();}
    @Override protected void onDestroy(){main.removeCallbacksAndMessages(null);client.close();documents.shutdownNow();super.onDestroy();}
    @Override protected void onSaveInstanceState(Bundle out){super.onSaveInstanceState(out);out.putString("query",query);out.putString("state",state.toString());if(draft!=null){out.putString("draft",draft.toString());out.putString("model",model.apo());out.putInt("scope",scope);out.putBoolean("dirty",dirty);JSONArray inputs=new JSONArray();for(BandRow row:bandRows)inputs.put(row.snapshot());out.putString("bandInputs",inputs.toString());}}
    String activeName(){String path=state.optString("active");return path.isEmpty()?"No active preset":label(new File(path).getName());}
    void render(){setTitle(draft==null?activeName():label(draft.optString("file")));if(getActionBar()!=null)getActionBar().setDisplayHomeAsUpEnabled(draft!=null);invalidateOptionsMenu();if(draft==null)renderLibrary();else renderEditor();}
    static String label(String filename){return filename.toLowerCase(Locale.ROOT).endsWith(".txt")?filename.substring(0,filename.length()-4):filename;}
    @Override public boolean onCreateOptionsMenu(Menu menu){if(draft!=null){menu.add(0,10,0,"Save").setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS);menu.add(0,11,1,"Reload");return true;}
        enabled=new Switch(this);enabled.setContentDescription("Use equalizer");enabled.setMinHeight(dp(48));enabled.setPadding(dp(8),0,dp(8),0);enabled.setSoundEffectsEnabled(false);menu.add(0,6,0,"Use equalizer").setActionView(enabled).setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS);
        search=new SearchView(this);search.setQueryHint("Search presets");search.setQuery(query,false);search.setOnQueryTextListener(new SearchView.OnQueryTextListener(){public boolean onQueryTextSubmit(String q){return false;}public boolean onQueryTextChange(String q){query=q;filterNames();return true;}});
        searchItem=menu.add(0,7,1,"Search").setIcon(R.drawable.ic_search).setActionView(search);searchItem.setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS|MenuItem.SHOW_AS_ACTION_COLLAPSE_ACTION_VIEW);
        menu.add(0,1,1,"Settings").setIcon(R.drawable.ic_settings).setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS);
        menu.add(0,5,2,"Edit Current");menu.add(0,2,3,"Create preset");menu.add(0,3,3,"Import preset");menu.add(0,4,5,"Refresh");updateState();return true;
    }
    @Override public boolean onOptionsItemSelected(MenuItem item){switch(item.getItemId()){
        case android.R.id.home:onBackPressed();return true;case 1:settings();return true;
        case 2:askName("Create preset","New preset",name->request(json("op","create","directory",state.optString("directory"),"name",name),r->refresh()));return true;
        case 3:startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("text/plain").addCategory(Intent.CATEGORY_OPENABLE),2);return true;
        case 5:editCurrent();return true;case 4:refresh();return true;case 10:save();return true;case 11:reloadDraft();return true;
    }return super.onOptionsItemSelected(item);}
    void renderLibrary(){LinearLayout root=column();libraryError=text("");libraryError.setVisibility(View.GONE);root.addView(libraryError);
        library=new ListView(this);library.setDividerHeight(dp(1));adapter=new BaseAdapter(){public int getCount(){return visible.size();}public Object getItem(int p){return visible.get(p);}public long getItemId(int p){return p;}public View getView(int p,View old,ViewGroup parent){String file=visible.get(p);LinearLayout row=new LinearLayout(EqualizerActivity.this);row.setGravity(Gravity.CENTER_VERTICAL);Button name=button(label(file),()->{endSearch();request(fileRequest("select",file),r->{state=r;updateState();});});name.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);row.addView(name,new LinearLayout.LayoutParams(0,dp(64),1));Button more=button("⋮",()->actions(file));more.setContentDescription("Actions for "+label(file));row.addView(more,new LinearLayout.LayoutParams(dp(48),dp(64)));return row;}};library.setAdapter(adapter);root.addView(library,new LinearLayout.LayoutParams(-1,0,1));setContentView(root);silent(root);filterNames();updateState();}
    void filterNames(){visible.clear();for(String n:names)if(label(n).toLowerCase(Locale.ROOT).contains(query.toLowerCase(Locale.ROOT)))visible.add(n);if(adapter!=null)adapter.notifyDataSetChanged();}
    void updateState(){if(draft!=null)return;setTitle(activeName());
        if(enabled!=null){enabled.setOnCheckedChangeListener(null);enabled.setChecked(!state.optBoolean("bypass",true));enabled.setEnabled(client.remote!=null);enabled.setOnCheckedChangeListener((v,on)->client.call(json("op","flags","bypass",!on),(r,e)->{if(isDestroyed())return;if(e!=null){updateState();showError(e);}else{state=r;updateState();}}));}
        String message=state.optString("error");if(state.optBoolean("previousLibrary"))message+=(message.isEmpty()?"":"\n")+"Previous directory’s preset is still active.";
        if(names.isEmpty())message+=(message.isEmpty()?"":"\n")+"No presets. Create or import a preset.";libraryMessage(message);
    }
    void libraryMessage(String message){if(libraryError==null)return;libraryError.setText(message);libraryError.setVisibility(message.isEmpty()?View.GONE:View.VISIBLE);}
    void endSearch(){
        View focused=getCurrentFocus();if(focused!=null)((android.view.inputmethod.InputMethodManager)getSystemService(INPUT_METHOD_SERVICE)).hideSoftInputFromWindow(focused.getWindowToken(),0);
        query="";if(search!=null){search.setQuery("",false);search.clearFocus();}if(searchItem!=null)searchItem.collapseActionView();if(library!=null)library.requestFocus();filterNames();
    }
    void editCurrent(){endSearch();request(json("op","readCurrent"),this::showDraft);}
    static String displayDirectory(String path){return path.replaceFirst("^/storage/emulated/0","Internal storage");}
    void refresh(){if(refreshing||client.remote==null||draft!=null)return;refreshing=true;loadPage(0,new ArrayList<>(),null);}
    void loadPage(int offset,List<String> found,String revision){JSONObject q=json("op","list","offset",offset);if(revision!=null)try{q.put("revision",revision);}catch(Exception ignored){}
        client.call(q,(r,e)->{if(isDestroyed())return;if(e!=null){refreshing=false;libraryMessage(e);return;}try{JSONArray page=r.getJSONArray("files");for(int i=0;i<page.length();i++)found.add(page.getString(i));if(r.getInt("next")>=0){loadPage(r.getInt("next"),found,r.getString("revision"));return;}refreshing=false;state=r;names.clear();names.addAll(found);filterNames();updateState();}catch(Exception failure){refreshing=false;showError(failure.getMessage());}});}
    void actions(String file){new AlertDialog.Builder(this).setTitle(label(file)).setItems(new String[]{"Edit","Rename","Duplicate","Export","Delete"},(d,index)->{
        if(index==0){open(file);return;}
        if(index==2){askName("Duplicate preset",label(file)+" copy",name->request(fileRequest("duplicate",file).put("name",name),r->refresh()));return;}
        request(fileRequest(index==3?"read":"stat",file),entry->{
            if(index==3){exportText=entry.getString("apo");exportName=label(file);startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("text/plain").addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE,file),3);}
            else if(index==1)askName("Rename preset",label(file),name->request(fileRequest("rename",file).put("name",name).put("fingerprint",entry.getString("fingerprint")),r->refresh()));
            else new AlertDialog.Builder(this).setTitle("Delete "+label(file)+"?").setMessage("This deletes the preset file.").setNegativeButton("Cancel",null).setPositiveButton("Delete",(dialog,w)->request(json("op","delete","file",file,"directory",entry.optString("directory"),"fingerprint",entry.optString("fingerprint")),r->refresh())).show();
        });
    }).show();}
    void showDraft(JSONObject entry)throws Exception{draft=entry;model=EqModel.read(entry.getString("apo"));scope=EqModel.BOTH;dirty=false;render();}
    void open(String file){request(fileRequest("read",file),this::showDraft);}
    void reloadDraft(){if(saving)return;Runnable reload=()->request(json("op","read","file",draft.optString("file"),"directory",draft.optString("directory")),entry->{draft=entry;model=EqModel.read(entry.getString("apo"));dirty=false;render();});if(dirty)new AlertDialog.Builder(this).setTitle("Reload and discard unsaved edits?").setNegativeButton("Cancel",null).setPositiveButton("Reload",(d,w)->reload.run()).show();else reload.run();}
    void renderEditor(){main.removeCallbacks(validateFields);inputRevision++;bandRows.clear();changedRow=null;int position=editorScroll==null?0:editorScroll.getScrollY();editorScroll=new ScrollView(this);editor=column();editor.setFocusableInTouchMode(true);editor.setPadding(dp(8),0,dp(8),dp(16));editorScroll.addView(editor);setContentView(editorScroll);
        graph=new Graph();editor.addView(graph,new LinearLayout.LayoutParams(-1,dp(170)));
        RadioGroup tabs=new RadioGroup(this);tabs.setOrientation(LinearLayout.HORIZONTAL);String[] titles={"Both","Left","Right"};for(int i=0;i<3;i++){RadioButton b=new RadioButton(this);b.setId(100+i);b.setText(titles[i]);b.setMinHeight(dp(48));tabs.addView(b,new RadioGroup.LayoutParams(0,-2,1));}tabs.check(100+scope);tabs.setOnCheckedChangeListener((g,id)->{if(id==100+scope)return;int target=id-100;tabs.check(100+scope);if(!saving)validateRows(()->{hideKeyboard();scope=target;renderEditor();},-1,false);});editor.addView(tabs);
        Button preamp=button(String.format(Locale.ROOT,"%s preamp: %+.2f dB",titles[scope],model.preamps[scope]),this::preamp);editor.addView(preamp);
        effective=text(effectiveText(null));editor.addView(effective);
        filterRows=column();editor.addView(filterRows);
        for(int i=0;i<model.filters.size();i++)if(model.filters.get(i).scope==scope)addFilterRow(i);
        addBand=button("Add filter",this::addFilter);addBand.setEnabled(model.canAdd(scope));editor.addView(addBand);if(!model.canAdd(scope))editor.addView(text("Each channel supports 31 filters including Both. Remove a filter to add another in this tab."));
        restoredInputs=null;silent(editor);editor.requestFocus();refreshGraph();editorScroll.post(()->editorScroll.scrollTo(0,position));}
    String effectiveText(JSONObject response){return "Automatic headroom: "+(state.optBoolean("headroom",true)?response==null?"—":String.format(Locale.ROOT,"%.2f dB",response.optDouble("headroomDb")):"Off");}
    void hideKeyboard(){View focused=getCurrentFocus();if(focused!=null)((android.view.inputmethod.InputMethodManager)getSystemService(INPUT_METHOD_SERVICE)).hideSoftInputFromWindow(focused.getWindowToken(),0);}
    void scheduleValidation(){main.removeCallbacks(validateFields);main.postDelayed(validateFields,350);}
    void edited(BandRow row){if(saving)return;dirty=true;changedRow=row;inputRevision++;graphRevision++;scheduleValidation();}
    void enableTree(View view,boolean enable){view.setEnabled(enable);if(view instanceof ViewGroup)for(int i=0;i<((ViewGroup)view).getChildCount();i++)enableTree(((ViewGroup)view).getChildAt(i),enable);}
    void lockEditor(boolean lock){saving=lock;enableTree(editor,!lock);if(!lock){for(BandRow row:bandRows)row.gainEnabled();addBand.setEnabled(model.canAdd(scope));}}
    /** Validate a complete snapshot of visible fields; typing never rebuilds their views. */
    void validateRows(Runnable after,int remove,boolean append){
        if(draft==null||saving)return;main.removeCallbacks(validateFields);final int revision=++inputRevision;
        EqModel candidate=model.copy();boolean valid=true;
        for(BandRow row:bandRows){row.error("");if(row.index==remove)continue;try{candidate.filters.set(row.index,row.read());}catch(IllegalArgumentException e){row.error(e.getMessage());valid=false;}}
        if(!valid){if(after!=null)revealError();return;}
        if(remove>=0)candidate.filters.remove(remove);
        if(append){EqModel.Band band=new EqModel.Band();band.scope=scope;candidate.filters.add(band);}
        if(after!=null)lockEditor(true);
        client.call(json("op","validate","apo",candidate.apo()),(r,e)->{
            if(isDestroyed()||draft==null||revision!=inputRevision)return;
            if(after!=null)lockEditor(false);
            if(e!=null){BandRow row=changedRow!=null?changedRow:bandRows.isEmpty()?null:bandRows.get(0);if(row!=null){row.error(e);if(after!=null)revealError();}else toast(e);return;}
            model=EqModel.read(r.optString("apo"));for(BandRow row:bandRows)if(row.index<model.filters.size())row.syncSlider();refreshGraph();
            if(after!=null)after.run();
        });
    }
    void revealError(){for(BandRow row:bandRows)if(row.problem.getVisibility()==View.VISIBLE){row.problem.requestRectangleOnScreen(new Rect(0,0,row.problem.getWidth(),row.problem.getHeight()),false);break;}}
    void addFilter(){if(saving||!model.canAdd(scope))return;validateRows(()->{dirty=true;renderEditor();BandRow row=bandRows.get(bandRows.size()-1);row.hz.requestFocus();row.hz.selectAll();row.hz.post(()->{row.hz.requestRectangleOnScreen(new Rect(0,0,row.hz.getWidth(),row.hz.getHeight()),false);((android.view.inputmethod.InputMethodManager)getSystemService(INPUT_METHOD_SERVICE)).showSoftInput(row.hz,android.view.inputmethod.InputMethodManager.SHOW_IMPLICIT);});},-1,true);}
    void removeFilter(int index){if(saving)return;validateRows(()->{dirty=true;hideKeyboard();renderEditor();},index,false);}
    void addFilterRow(int index){BandRow row=new BandRow(index);bandRows.add(row);filterRows.addView(row);}
    static String displayNumber(double value){return java.math.BigDecimal.valueOf(value).stripTrailingZeros().toPlainString();}
    final class BandRow extends LinearLayout {
        final int index;final CheckBox on;final Spinner type,kind;final EditText hz,gain,width;final SeekBar slider;final TextView problem;double range;boolean binding=true,tracking;
        final String[] types={"PK","LSC","HSC","LS","HS","LPQ","HPQ","BP","NO","AP"},widths={"Q","BW Oct","slope"};
        BandRow(int index){super(EqualizerActivity.this);this.index=index;setOrientation(VERTICAL);setPadding(0,0,0,0);EqModel.Band band=model.filters.get(index);
            JSONObject saved=null;if(restoredInputs!=null)for(int i=0;i<restoredInputs.length();i++){JSONObject item=restoredInputs.optJSONObject(i);if(item!=null&&item.optInt("index",-1)==index)saved=item;}
            LinearLayout first=line();type=dropdown(types,saved==null?band.type:saved.optString("type"),"Filter type");first.addView(type,new LinearLayout.LayoutParams(dp(60),dp(40)));
            hz=field(first,"Frequency (Hz)","Hz",saved==null?displayNumber(band.hz):saved.optString("hz"),84);
            gain=field(first,"Gain (dB)","dB",saved==null?displayNumber(band.gain):saved.optString("gain"),72);
            kind=dropdown(widths,saved==null?band.widthKind:saved.optString("kind"),"Width mode");first.addView(kind,new LinearLayout.LayoutParams(dp(68),dp(40)));
            width=field(first,"Width","",saved==null?displayNumber(band.width):saved.optString("width"),60);addView(first);
            LinearLayout second=line();on=new CheckBox(EqualizerActivity.this);on.setChecked(saved==null?band.enabled:saved.optBoolean("enabled"));on.setMinHeight(dp(40));on.setContentDescription("Filter enabled");second.addView(on,new LinearLayout.LayoutParams(dp(48),dp(40)));
            slider=new SeekBar(EqualizerActivity.this);slider.setMinHeight(dp(40));slider.setContentDescription("Filter gain");second.addView(slider,new LinearLayout.LayoutParams(0,dp(40),1));
            Button remove=button("×",()->removeFilter(index));remove.setMinHeight(dp(40));remove.setTextSize(24);remove.setPadding(0,0,0,0);remove.setContentDescription("Remove filter");second.addView(remove,new LinearLayout.LayoutParams(dp(48),dp(40)));addView(second);
            problem=text("");problem.setTextColor(0xffb00020);problem.setTextSize(13);problem.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);addView(problem);error(saved==null?"":saved.optString("error"));
            View divider=new View(EqualizerActivity.this);divider.setBackgroundColor(0xffdddddd);addView(divider,new LinearLayout.LayoutParams(-1,dp(1)));
            syncSlider();gainEnabled();binding=false;
            TextWatcher watcher=new TextWatcher(){public void beforeTextChanged(CharSequence s,int start,int count,int after){}public void onTextChanged(CharSequence s,int start,int before,int count){}public void afterTextChanged(Editable value){if(!binding)edited(BandRow.this);}};
            for(EditText input:new EditText[]{hz,gain,width})input.addTextChangedListener(watcher);
            on.setOnCheckedChangeListener((v,checked)->{if(!binding)edited(this);});
            for(Spinner menu:new Spinner[]{type,kind})menu.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener(){int last=menu.getSelectedItemPosition();public void onNothingSelected(AdapterView<?> p){}public void onItemSelected(AdapterView<?> p,View v,int pos,long id){if(pos==last)return;last=pos;gainEnabled();if(!binding)edited(BandRow.this);}});
            hz.setOnEditorActionListener((v,action,event)->{if(action!=android.view.inputmethod.EditorInfo.IME_ACTION_NEXT)return false;(gain.isEnabled()?gain:width).requestFocus();return true;});
            gain.setOnEditorActionListener((v,action,event)->{if(action!=android.view.inputmethod.EditorInfo.IME_ACTION_NEXT)return false;width.requestFocus();return true;});
            width.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_DONE);width.setOnEditorActionListener((v,action,event)->{if(action!=android.view.inputmethod.EditorInfo.IME_ACTION_DONE)return false;hideKeyboard();editor.requestFocus();validateRows(null,-1,false);return true;});
            slider.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener(){public void onStartTrackingTouch(SeekBar v){tracking=true;}public void onProgressChanged(SeekBar v,int progress,boolean fromUser){if(fromUser&&!saving){gain.setText(displayNumber(Math.round((progress/10.0-range)*10)/10.0));}}public void onStopTrackingTouch(SeekBar v){tracking=false;validateRows(null,-1,false);}});
        }
        LinearLayout line(){LinearLayout line=new LinearLayout(EqualizerActivity.this);line.setGravity(Gravity.CENTER_VERTICAL);return line;}
        EditText field(LinearLayout line,String caption,String unit,String value,int size){LinearLayout box=line();box.setPadding(dp(2),0,dp(2),0);EditText input=new EditText(EqualizerActivity.this);input.setTextSize(16);input.setSingleLine();input.setPadding(dp(2),input.getPaddingTop(),dp(2),input.getPaddingBottom());input.setFilters(new InputFilter[]{new InputFilter.LengthFilter(64)});input.setMinHeight(dp(40));input.setInputType(android.text.InputType.TYPE_CLASS_NUMBER|android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL|android.text.InputType.TYPE_NUMBER_FLAG_SIGNED);input.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_NEXT);input.setContentDescription(caption);input.setText(value);box.addView(input,new LinearLayout.LayoutParams(0,dp(40),1));if(!unit.isEmpty()){TextView label=new TextView(EqualizerActivity.this);label.setText(unit);label.setTextSize(12);label.setPadding(dp(2),0,0,0);box.addView(label);}line.addView(box,new LinearLayout.LayoutParams(0,dp(40),size));return input;}
        Spinner dropdown(String[] options,String value,String description){Spinner menu=new Spinner(EqualizerActivity.this,Spinner.MODE_DROPDOWN){final Paint arrow=new Paint(Paint.ANTI_ALIAS_FLAG);@Override protected void dispatchDraw(Canvas canvas){super.dispatchDraw(canvas);arrow.setColor(isEnabled()?0xff757575:0xffbdbdbd);float x=getWidth()-dp(9),y=getHeight()/2f;Path path=new Path();path.moveTo(x-dp(4),y-dp(2));path.lineTo(x+dp(4),y-dp(2));path.lineTo(x,y+dp(2));path.close();canvas.drawPath(path,arrow);}};android.util.TypedValue background=new android.util.TypedValue();getTheme().resolveAttribute(android.R.attr.selectableItemBackground,background,true);menu.setBackgroundResource(background.resourceId);menu.setPadding(0,0,dp(18),0);ArrayAdapter<String> adapter=new ArrayAdapter<String>(EqualizerActivity.this,android.R.layout.simple_spinner_item,options){@Override public View getView(int position,View convert,ViewGroup parent){TextView selected=(TextView)super.getView(position,convert,parent);selected.setTextSize(16);selected.setPadding(dp(4),0,0,0);if(description.equals("Width mode")&&options[position].equals("BW Oct"))selected.setText("BW");return selected;}};adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);menu.setAdapter(adapter);menu.setDropDownWidth(dp(144));menu.setSelection(Math.max(0,Arrays.asList(options).indexOf(value)));menu.setContentDescription(description);menu.setMinimumHeight(dp(40));return menu;}
        boolean hasGain(){String selected=types[type.getSelectedItemPosition()];return selected.equals("PK")||selected.startsWith("LS")||selected.startsWith("HS");}
        void gainEnabled(){gain.setEnabled(!saving&&hasGain());slider.setEnabled(!saving&&hasGain());}
        void error(String message){problem.setText(message);problem.setVisibility(message.isEmpty()?View.GONE:View.VISIBLE);}
        double readNumber(EditText input,String name){try{double value=Double.parseDouble(input.getText().toString());if(Double.isFinite(value))return value;}catch(NumberFormatException ignored){}throw new IllegalArgumentException(name+": enter a finite number");}
        EqModel.Band read(){EqModel.Band band=new EqModel.Band();band.scope=scope;band.enabled=on.isChecked();band.type=types[type.getSelectedItemPosition()];band.hz=readNumber(hz,"Frequency");band.gain=hasGain()?readNumber(gain,"Gain"):0;band.widthKind=widths[kind.getSelectedItemPosition()];band.width=readNumber(width,"Width");return band;}
        void syncSlider(){if(tracking)return;double value=model.filters.get(index).gain;range=Math.max(24,Math.ceil(Math.abs(value)));slider.setMax((int)Math.round(range*20));slider.setKeyProgressIncrement(1);slider.setProgress((int)Math.round((value+range)*10));}
        JSONObject snapshot(){return json("index",index,"enabled",on.isChecked(),"type",types[type.getSelectedItemPosition()],"hz",hz.getText().toString(),"gain",gain.getText().toString(),"kind",widths[kind.getSelectedItemPosition()],"width",width.getText().toString(),"error",problem.getText().toString());}
    }
    void refreshGraph(){if(draft==null||client.remote==null)return;final int revision=++graphRevision;client.call(json("op","graph","apo",model.apo()),(r,e)->{if(draft==null||revision!=graphRevision||isDestroyed())return;if(e!=null){effective.setText(effectiveText(null));return;}graph.data=r;graph.invalidate();effective.setText(effectiveText(r));});}
    EditText number(LinearLayout box,String label,double value){box.addView(text(label));EditText input=new EditText(this);input.setSingleLine();input.setInputType(android.text.InputType.TYPE_CLASS_NUMBER|android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL|android.text.InputType.TYPE_NUMBER_FLAG_SIGNED);input.setText(Double.toString(value));box.addView(input);return input;}
    double value(EditText input){try{double v=Double.parseDouble(input.getText().toString());if(!Double.isFinite(v))throw new NumberFormatException();return v;}catch(Exception e){input.setError("Enter a finite number");throw new IllegalArgumentException("Check the highlighted value");}}
    interface Candidate {EqModel get() throws Exception;}
    void numericDialog(String title,LinearLayout box,Candidate candidate,Runnable delete){TextView error=text("");error.setTextColor(0xffb00020);box.addView(error);ScrollView scroll=new ScrollView(this);scroll.addView(box);AlertDialog.Builder builder=new AlertDialog.Builder(this).setTitle(title).setView(scroll).setNegativeButton("Cancel",null).setPositiveButton("Apply",null);if(delete!=null)builder.setNeutralButton("Delete",(d,w)->delete.run());AlertDialog dialog=builder.create();dialog.setOnShowListener(unused->{silent(dialog.getWindow().getDecorView());dialog.getButton(-1).setOnClickListener(v->{try{EqModel copy=candidate.get();dialog.getButton(-1).setEnabled(false);client.call(json("op","validate","apo",copy.apo()),(r,e)->{dialog.getButton(-1).setEnabled(true);if(e!=null){error.setText(e);scroll.post(()->scroll.smoothScrollTo(0,box.getHeight()));return;}model=EqModel.read(r.optString("apo"));dirty=true;dialog.dismiss();renderEditor();});}catch(Exception e){error.setText(e.getMessage());}});});dialog.show();dialog.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);}
    void preamp(){if(saving)return;validateRows(this::preampDialog,-1,false);}
    void preampDialog(){hideKeyboard();LinearLayout box=column();EditText input=number(box,new String[]{"Both","Left","Right"}[scope]+" preamp (dB)",model.preamps[scope]);numericDialog("Preamp",box,()->{EqModel copy=model.copy();copy.preamps[scope]=value(input);return copy;},null);}
    void save(){if(saving)return;validateRows(()->{hideKeyboard();saveValidated();},-1,false);}
    void saveValidated(){Runnable proceed=()->{if(draft.optBoolean("includes"))askName("Save self-contained copy",label(draft.optString("file"))+" edited",name->saveTo(name));else saveTo(null);};
        if(draft.optBoolean("external"))new AlertDialog.Builder(this).setTitle("Save normalized APO text?").setMessage("Saving writes normalized APO commands and removes comments and formatting. Presets with Includes are saved as a new self-contained copy; shared dependency files stay intact.").setNegativeButton("Cancel",null).setPositiveButton("Continue",(d,w)->proceed.run()).show();else proceed.run();}
    void saveTo(String name){JSONObject q=json("op","save","file",draft.optString("file"),"directory",draft.optString("directory"),"fingerprint",draft.optString("fingerprint"),"apo",model.apo(),"normalizeConfirmed",true);if(name!=null)try{q.put("name",name);}catch(Exception ignored){}lockEditor(true);client.call(q,(r,e)->{if(isDestroyed())return;lockEditor(false);if(e!=null){showError(e);return;}draft=r;model=EqModel.read(r.optString("apo"));dirty=false;render();toast(r.optBoolean("copied")?"Copy saved. Select it in the library to activate.":"Preset saved");});}
    void askName(String title,String initial,Input action){EditText input=new EditText(this);input.setSingleLine();input.setText(initial);AlertDialog dialog=new AlertDialog.Builder(this).setTitle(title).setView(input).setNegativeButton("Cancel",null).setPositiveButton("Save",null).create();dialog.setOnShowListener(d->{silent(dialog.getWindow().getDecorView());dialog.getButton(-1).setOnClickListener(v->{try{String name=input.getText().toString().trim();PresetFiles.filename(name);action.accept(name);dialog.dismiss();}catch(Exception e){input.setError(e.getMessage());}});});dialog.show();}
    void settings(){LinearLayout box=column();box.addView(button("Preset directory\n"+displayDirectory(state.optString("directory")),()->startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE).putExtra(DocumentsContract.EXTRA_INITIAL_URI,Uri.parse("content://com.android.externalstorage.documents/document/primary%3A")),1)));
        Switch auto=new Switch(this);auto.setText("Automatic headroom");auto.setMinHeight(dp(56));auto.setChecked(state.optBoolean("headroom",true));auto.setOnCheckedChangeListener((v,on)->request(json("op","flags","headroom",on),r->state=r));box.addView(auto);box.addView(text("Adds equal attenuation to both channels. Effective preamps include shared and channel adjustments."));box.addView(button("Audio status",()->request(json("op","state"),r->{state=r;new AlertDialog.Builder(this).setTitle("Audio status").setMessage(audioStatus()).setPositiveButton("OK",null).show();})));silent(box);new AlertDialog.Builder(this).setTitle("Equalizer settings").setView(box).setPositiveButton("Done",null).show();}
    String audioStatus(){JSONObject audio=state.optJSONObject("audio");if(audio==null)return state.optString("audioError","Audio status unavailable");StringBuilder out=new StringBuilder(state.optBoolean("bypass",true)?"EQ bypassed":"EQ enabled");JSONArray outputs=audio.optJSONArray("outputs");if(outputs==null||outputs.length()==0)out.append("\nNo supported stereo PCM output");else for(int i=0;i<outputs.length();i++){JSONObject o=outputs.optJSONObject(i);if(o==null)continue;out.append("\nOutput ").append(o.optInt("id")).append(": ").append(o.optInt("mixerRate")).append(" Hz\nClipped samples L/R: ").append(o.optLong("clippedL")).append('/').append(o.optLong("clippedR"));if(o.optInt("requestedRevision")!=audio.optInt("revision"))out.append("\nRoute bypassed: preset is incompatible");else if(o.optInt("appliedRevision")!=o.optInt("requestedRevision"))out.append("\nPending audio transition");}out.append("\n").append(state.optString("error"));return out.toString();}
    String primaryId(Uri uri,boolean tree) throws Exception {if(!"com.android.externalstorage.documents".equals(uri.getAuthority()))throw new IOException("Select a folder or preset in primary internal storage");String id=tree?DocumentsContract.getTreeDocumentId(uri):DocumentsContract.getDocumentId(uri);if(!id.startsWith("primary:"))throw new IOException("Select primary internal storage; SD cards are not supported");return id.substring(8);}
    @Override protected void onActivityResult(int code,int result,Intent data){super.onActivityResult(code,result,data);if(result!=RESULT_OK||data==null||data.getData()==null)return;Uri uri=data.getData();try{
        if(code==1){String relative=primaryId(uri,true);request(json("op","directory","relative",relative),r->{state=r;names.clear();render();refresh();});}
        else if(code==2){String relative=primaryId(uri,false);int slash=relative.lastIndexOf('/');String folder=slash<0?"":relative.substring(0,slash),file=relative.substring(slash+1);askName("Import self-contained preset",label(file),name->request(json("op","importFile","relative",folder,"file",file,"name",name,"directory",state.optString("directory")),r->{toast("Preset imported. Select it to activate.");refresh();}));}
        else if(code==3){final String content=exportText;documents.execute(()->{try(OutputStream out=getContentResolver().openOutputStream(uri,"wt")){if(out==null)throw new IOException("Cannot open export document");out.write(content.getBytes(StandardCharsets.UTF_8));out.flush();main.post(()->toast("Preset exported"));}catch(Exception e){main.post(()->showError(e.getMessage()));}});}
    }catch(Exception e){showError(e.getMessage());}}
    @Override public void onBackPressed(){if(saving)return;if(draft==null){if(searchItem!=null&&searchItem.isActionViewExpanded()){endSearch();return;}super.onBackPressed();return;}Runnable leave=()->{main.removeCallbacks(validateFields);inputRevision++;bandRows.clear();draft=null;model=null;dirty=false;editorScroll=null;render();refresh();};if(dirty)new AlertDialog.Builder(this).setTitle("Discard unsaved edits?").setNegativeButton("Keep editing",null).setPositiveButton("Discard",(d,w)->leave.run()).show();else leave.run();}
    final class Graph extends View {
        JSONObject data;final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
        Graph(){super(EqualizerActivity.this);setContentDescription("Total left and right response from 20 Hz to 20 kHz, including shared filters and preamps");}
        @Override protected void onDraw(Canvas canvas){super.onDraw(canvas);float left=dp(34),top=dp(14),width=getWidth()-left-dp(8),height=getHeight()-top-dp(24);paint.setTextSize(dp(10));paint.setStrokeWidth(dp(1));paint.setAlpha(255);
            for(int db=-24;db<=24;db+=12){float y=top+height*(24-db)/48;paint.setColor(0xffdddddd);canvas.drawLine(left,y,left+width,y,paint);paint.setColor(0xff666666);canvas.drawText(""+db,0,y+dp(3),paint);}
            // Each decade occupies one third of the logarithmic 20 Hz–20 kHz axis.
            String[] frequencies={"20 Hz","200 Hz","2 kHz","20 kHz"};for(int i=0;i<frequencies.length;i++){float x=left+width*i/3;paint.setColor(0xffdddddd);canvas.drawLine(x,top,x,top+height,paint);paint.setColor(0xff666666);float labelWidth=paint.measureText(frequencies[i]);canvas.drawText(frequencies[i],Math.max(left,Math.min(left+width-labelWidth,x-labelWidth/2)),getHeight()-dp(4),paint);}
            if(data==null)return;int[] order=scope==EqModel.LEFT?new int[]{1,0}:new int[]{0,1};for(int ch:order){JSONArray values=data.optJSONArray(ch==0?"left":"right");if(values==null||values.length()<2)continue;paint.setColor(ch==0?0xff008eae:0xffc06000);paint.setAlpha(scope==EqModel.BOTH||scope==ch+1?255:55);paint.setStrokeWidth(dp(2));Path path=new Path();for(int i=0;i<values.length();i++){float db=(float)Math.max(-24,Math.min(24,values.optDouble(i)));float x=left+width*i/(values.length()-1),y=top+height*(24-db)/48;if(i==0)path.moveTo(x,y);else path.lineTo(x,y);}paint.setPathEffect(ch==1?new DashPathEffect(new float[]{dp(6),dp(4)},0):null);paint.setStyle(Paint.Style.STROKE);canvas.drawPath(path,paint);paint.setStyle(Paint.Style.FILL);paint.setPathEffect(null);}paint.setAlpha(255);
        }
    }
}
