#include <windows.h>
#include <dxgi1_4.h>
#include <d3d11.h>
#include <d3d12.h>
#include <cstdio>
#include <d3dcompiler.h>
#define CHECK(x) do { HRESULT hr=(x); if(FAILED(hr)){printf("%s failed %08lx\n",#x,hr);return 1;} }while(0)
int main(int argc,char **argv){
 IDXGIFactory1 *f; CHECK(CreateDXGIFactory1(IID_PPV_ARGS(&f)));
 IDXGIAdapter1 *a; DXGI_ADAPTER_DESC1 desc;
 for(UINT i=0;;i++){
  CHECK(f->EnumAdapters1(i,&a));
  CHECK(a->GetDesc1(&desc));
  printf("%ls %04x:%04x flags=%u\n",desc.Description,desc.VendorId,desc.DeviceId,desc.Flags);
  if(!(desc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE)&&desc.VendorId==0x1af4)break;
  a->Release();
 }
 const char shader[] = R"(
 float4 vs(uint id : SV_VertexID) : SV_Position {
    float2 v[3] = {float2(-.8,-.8),float2(0,.8),float2(.8,-.8)};
    return float4(v[id],0,1);
 }
 float4 ps() : SV_Target { return float4(1,0,0,1); }
 )";
 ID3DBlob *vs,*ps;
 CHECK(D3DCompile(shader,sizeof(shader)-1,nullptr,nullptr,nullptr,"vs","vs_5_0",0,0,&vs,nullptr));
 CHECK(D3DCompile(shader,sizeof(shader)-1,nullptr,nullptr,nullptr,"ps","ps_5_0",0,0,&ps,nullptr));
 float color[]={0,0,1,1};
 auto check_pixels=[](int version,void *p,UINT stride){
  auto corner=*(UINT*)p;
  auto center=((UINT*)((BYTE*)p+32*stride))[32];
  printf("D3D%d center=%08x corner=%08x\n",version,center,corner);
  return center!=0xff0000ff || corner!=0xffff0000;
 };
 if(argc==1){
  ID3D11Device *d; ID3D11DeviceContext *c;
  CHECK(D3D11CreateDevice(a,D3D_DRIVER_TYPE_UNKNOWN,nullptr,0,nullptr,0,D3D11_SDK_VERSION,&d,nullptr,&c));
  D3D11_TEXTURE2D_DESC t={64,64,1,1,DXGI_FORMAT_R8G8B8A8_UNORM,{1,0},D3D11_USAGE_DEFAULT,D3D11_BIND_RENDER_TARGET};
  ID3D11Texture2D *r,*b; ID3D11RenderTargetView *v;
  CHECK(d->CreateTexture2D(&t,nullptr,&r)); CHECK(d->CreateRenderTargetView(r,nullptr,&v));
  t.Usage=D3D11_USAGE_STAGING;t.BindFlags=0;t.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
  CHECK(d->CreateTexture2D(&t,nullptr,&b));
  c->ClearRenderTargetView(v,color);
  ID3D11VertexShader *vertex;
  ID3D11PixelShader *pixel;
  CHECK(d->CreateVertexShader(vs->GetBufferPointer(),vs->GetBufferSize(),nullptr,&vertex));
  CHECK(d->CreatePixelShader(ps->GetBufferPointer(),ps->GetBufferSize(),nullptr,&pixel));
  D3D11_VIEWPORT vp={0,0,64,64,0,1};
  c->RSSetViewports(1,&vp);
  c->OMSetRenderTargets(1,&v,nullptr);
  c->VSSetShader(vertex,nullptr,0);
  c->PSSetShader(pixel,nullptr,0);
  c->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
  c->Draw(3,0);
  c->CopyResource(b,r);
  D3D11_MAPPED_SUBRESOURCE m; CHECK(c->Map(b,0,D3D11_MAP_READ,0,&m));
  bool failed=check_pixels(11,m.pData,m.RowPitch);
  c->Unmap(b,0);
  return failed;
 }
 ID3D12Device *d; CHECK(D3D12CreateDevice(a,D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&d)));
 ID3D12CommandQueue *q; D3D12_COMMAND_QUEUE_DESC qd={}; CHECK(d->CreateCommandQueue(&qd,IID_PPV_ARGS(&q)));
 ID3D12CommandAllocator *ca; CHECK(d->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,IID_PPV_ARGS(&ca)));
 ID3D12GraphicsCommandList *l; CHECK(d->CreateCommandList(0,D3D12_COMMAND_LIST_TYPE_DIRECT,ca,nullptr,IID_PPV_ARGS(&l)));
 D3D12_HEAP_PROPERTIES h={D3D12_HEAP_TYPE_DEFAULT}; h.CreationNodeMask=h.VisibleNodeMask=1;
 D3D12_RESOURCE_DESC t={D3D12_RESOURCE_DIMENSION_TEXTURE2D,0,64,64,1,1,DXGI_FORMAT_R8G8B8A8_UNORM,{1,0},D3D12_TEXTURE_LAYOUT_UNKNOWN,D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET};
 ID3D12Resource *r,*b; CHECK(d->CreateCommittedResource(&h,D3D12_HEAP_FLAG_NONE,&t,D3D12_RESOURCE_STATE_RENDER_TARGET,nullptr,IID_PPV_ARGS(&r)));
 h.Type=D3D12_HEAP_TYPE_READBACK;
 t={D3D12_RESOURCE_DIMENSION_BUFFER,0,16384,1,1,1,DXGI_FORMAT_UNKNOWN,{1,0},D3D12_TEXTURE_LAYOUT_ROW_MAJOR};
 CHECK(d->CreateCommittedResource(&h,D3D12_HEAP_FLAG_NONE,&t,D3D12_RESOURCE_STATE_COPY_DEST,nullptr,IID_PPV_ARGS(&b)));
 ID3D12DescriptorHeap *dh; D3D12_DESCRIPTOR_HEAP_DESC hd={D3D12_DESCRIPTOR_HEAP_TYPE_RTV,1};
 CHECK(d->CreateDescriptorHeap(&hd,IID_PPV_ARGS(&dh)));
 auto v=dh->GetCPUDescriptorHandleForHeapStart(); d->CreateRenderTargetView(r,nullptr,v); l->ClearRenderTargetView(v,color,0,nullptr);
 D3D12_ROOT_SIGNATURE_DESC rd={};
 ID3DBlob *signature;
 CHECK(D3D12SerializeRootSignature(&rd,D3D_ROOT_SIGNATURE_VERSION_1,&signature,nullptr));
 ID3D12RootSignature *root;
 CHECK(d->CreateRootSignature(0,signature->GetBufferPointer(),signature->GetBufferSize(),IID_PPV_ARGS(&root)));
 D3D12_GRAPHICS_PIPELINE_STATE_DESC pd={};
 pd.pRootSignature=root;
 pd.VS={vs->GetBufferPointer(),vs->GetBufferSize()};
 pd.PS={ps->GetBufferPointer(),ps->GetBufferSize()};
 pd.RasterizerState.FillMode=D3D12_FILL_MODE_SOLID;
 pd.RasterizerState.CullMode=D3D12_CULL_MODE_NONE;
 pd.RasterizerState.DepthClipEnable=TRUE;
 pd.BlendState.RenderTarget[0].RenderTargetWriteMask=D3D12_COLOR_WRITE_ENABLE_ALL;
 pd.SampleMask=UINT_MAX;
 pd.PrimitiveTopologyType=D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
 pd.NumRenderTargets=1;
 pd.RTVFormats[0]=DXGI_FORMAT_R8G8B8A8_UNORM;
 pd.SampleDesc.Count=1;
 ID3D12PipelineState *state;
 CHECK(d->CreateGraphicsPipelineState(&pd,IID_PPV_ARGS(&state)));
 D3D12_VIEWPORT vp={0,0,64,64,0,1};
 RECT scissor={0,0,64,64};
 l->RSSetViewports(1,&vp);
 l->RSSetScissorRects(1,&scissor);
 l->OMSetRenderTargets(1,&v,FALSE,nullptr);
 l->SetGraphicsRootSignature(root);
 l->SetPipelineState(state);
 l->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
 l->DrawInstanced(3,1,0,0);
 D3D12_RESOURCE_BARRIER bar={};bar.Transition={r,0,D3D12_RESOURCE_STATE_RENDER_TARGET,D3D12_RESOURCE_STATE_COPY_SOURCE};l->ResourceBarrier(1,&bar);
 D3D12_TEXTURE_COPY_LOCATION src={r,D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX},dst={b,D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT};
 dst.PlacedFootprint={0,{DXGI_FORMAT_R8G8B8A8_UNORM,64,64,1,256}};l->CopyTextureRegion(&dst,0,0,0,&src,nullptr);
 CHECK(l->Close());ID3D12CommandList *lists[]={l};q->ExecuteCommandLists(1,lists);
 ID3D12Fence *fence; CHECK(d->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)));
 HANDLE event=CreateEvent(nullptr,FALSE,FALSE,nullptr);CHECK(q->Signal(fence,1));CHECK(fence->SetEventOnCompletion(1,event));
 if(WaitForSingleObject(event,10000)!=WAIT_OBJECT_0)return 2;
 void *p; CHECK(b->Map(0,nullptr,&p));
 bool failed=check_pixels(12,p,256);
 b->Unmap(0,nullptr);
 return failed;
}
